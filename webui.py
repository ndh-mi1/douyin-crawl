"""Local web UI (Phase 10) — FastAPI on 127.0.0.1 only."""

import logging
import re
import threading
from pathlib import Path

import config
from core.errors import AppError, PipelineError
from core.pipeline import JobStatus, create_job_paths, make_job_id, read_status, run_pipeline, write_status

logger = logging.getLogger(__name__)

HOST = "127.0.0.1"
PORT = 8765
MAX_UPLOAD_BYTES = 500 * 1024 * 1024  # 500 MiB soft limit


def _safe_filename(name):
    base = Path(name or "upload.mp4").name
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") or "upload.mp4"
    return base[:120]


def create_app():
    from fastapi import FastAPI, File, Form, HTTPException, UploadFile
    from fastapi.responses import FileResponse, HTMLResponse

    app = FastAPI(title="douyin local UI", docs_url=None, redoc_url=None)
    lock = threading.Lock()
    running = set()  # type: set[str]

    def _run_job(
        job_id,
        video_path,
        dub,
        keep_music,
        replace_audio,
        duck_original,
        model,
        device,
        output_path,
    ):
        try:
            run_pipeline(
                video_path,
                dub=dub,
                keep_music=keep_music,
                replace_audio=replace_audio,
                duck_original=duck_original,
                model=model,
                device=device,
                output_path=output_path,
                job_id=job_id,
            )
        except AppError as exc:
            logger.error("Job %s failed: %s", job_id, exc)
        except Exception:  # noqa: BLE001
            logger.exception("Job %s crashed", job_id)
        finally:
            with lock:
                running.discard(job_id)

    @app.get("/", response_class=HTMLResponse)
    def index():
        return INDEX_HTML

    @app.get("/api/health")
    def health():
        return {"ok": True, "host": HOST, "port": PORT}

    @app.post("/api/jobs")
    async def start_job(
        video: UploadFile = File(...),
        dub: str = Form("false"),
        replace_audio: str = Form("false"),
        duck_original: str = Form("false"),
        model: str = Form(config.WHISPER_MODEL),
        device: str = Form(config.WHISPER_DEVICE),
    ):
        dub_flag = str(dub).strip().lower() in {"1", "true", "yes", "on"}
        replace_flag = str(replace_audio).strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        duck_flag = str(duck_original).strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        if (replace_flag or duck_flag) and not dub_flag:
            raise HTTPException(
                status_code=400,
                detail="replace_audio/duck_original requires dub=true",
            )
        keep_music_flag = bool(dub_flag and not replace_flag and not duck_flag)

        filename_raw = (video.filename or "").strip()
        if not filename_raw:
            raise HTTPException(status_code=400, detail="Missing upload filename")
        filename = _safe_filename(filename_raw)
        suffix = Path(filename).suffix.lower()
        if suffix not in config.SUPPORTED_VIDEO_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported extension. Use: {sorted(config.SUPPORTED_VIDEO_EXTENSIONS)}",
            )

        config.ensure_directories()
        stem = Path(filename).stem or "upload"
        job_id = make_job_id(stem)
        try:
            paths = create_job_paths(stem, job_id=job_id)
        except PipelineError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        upload_path = paths.root / filename
        size = 0
        with upload_path.open("wb") as handle:
            while True:
                chunk = await video.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    handle.close()
                    upload_path.unlink(missing_ok=True)
                    raise HTTPException(
                        status_code=413,
                        detail=f"Upload exceeds {MAX_UPLOAD_BYTES} bytes",
                    )
                handle.write(chunk)

        if size <= 0:
            raise HTTPException(status_code=400, detail="Empty upload")

        status = JobStatus(
            job_id=job_id,
            status="pending",
            stage="queued",
            input=str(upload_path),
            dub=dub_flag,
            replace_audio=replace_flag,
            model=model,
            device=device,
            artifacts={"job_dir": str(paths.root), "upload": str(upload_path)},
        )
        write_status(paths.status_path, status)

        with lock:
            running.add(job_id)
        thread = threading.Thread(
            target=_run_job,
            kwargs={
                "job_id": job_id,
                "video_path": upload_path,
                "dub": dub_flag,
                "keep_music": keep_music_flag,
                "replace_audio": replace_flag,
                "duck_original": duck_flag,
                "model": (model or config.WHISPER_MODEL).strip(),
                "device": (device or config.WHISPER_DEVICE).strip(),
                "output_path": paths.output,
            },
            daemon=True,
            name=f"job-{job_id}",
        )
        thread.start()
        return {
            "job_id": job_id,
            "status_url": f"/api/jobs/{job_id}",
            "output_url": f"/api/jobs/{job_id}/output",
        }

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> dict:
        if Path(job_id).name != job_id or ".." in job_id:
            raise HTTPException(status_code=400, detail="Invalid job_id")
        status_path = config.JOBS_DIR / job_id / "status.json"
        if not status_path.is_file():
            raise HTTPException(status_code=404, detail="Job not found")
        try:
            status = read_status(status_path)
        except PipelineError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        payload = status.to_dict()
        with lock:
            payload["running"] = job_id in running
        payload["output_ready"] = bool(
            status.output and Path(status.output).is_file() and status.status == "done"
        )
        return payload

    @app.get("/api/jobs/{job_id}/output")
    def get_output(job_id: str):
        if Path(job_id).name != job_id or ".." in job_id:
            raise HTTPException(status_code=400, detail="Invalid job_id")
        status_path = config.JOBS_DIR / job_id / "status.json"
        if not status_path.is_file():
            raise HTTPException(status_code=404, detail="Job not found")
        status = read_status(status_path)
        if status.status != "done" or not status.output:
            raise HTTPException(status_code=409, detail="Output not ready")
        out = Path(status.output)
        if not out.is_file():
            raise HTTPException(status_code=404, detail="Output file missing")
        return FileResponse(
            path=out,
            media_type="video/mp4",
            filename=out.name,
        )

    return app


INDEX_HTML = """<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Dịch video sang tiếng Việt</title>
  <style>
    :root {
      --bg: #f3efe6;
      --panel: #fffdf8;
      --text: #1c2420;
      --muted: #5c6b63;
      --accent: #0f7a5a;
      --accent-soft: #d8f0e6;
      --warn: #9a6b12;
      --danger: #b42318;
      --border: #d9d2c4;
      --shadow: 0 12px 40px rgba(28, 36, 32, 0.08);
      --font: "Segoe UI", "Be Vietnam Pro", "Roboto", sans-serif;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; min-height: 100vh; color: var(--text); font-family: var(--font);
      background:
        linear-gradient(180deg, #e7f4ee 0%, transparent 42%),
        radial-gradient(800px 400px at 100% 0%, #f7e7c8 0%, transparent 55%),
        var(--bg);
    }
    main { max-width: 680px; margin: 0 auto; padding: 2rem 1.1rem 3.5rem; }
    header { margin-bottom: 1.5rem; }
    .eyebrow {
      display: inline-block; font-size: 0.8rem; font-weight: 600;
      color: var(--accent); background: var(--accent-soft);
      padding: 0.25rem 0.65rem; border-radius: 999px; margin-bottom: 0.75rem;
    }
    h1 {
      margin: 0 0 0.5rem; font-size: clamp(1.65rem, 4vw, 2.15rem);
      line-height: 1.2; letter-spacing: -0.02em;
    }
    .lead { margin: 0; color: var(--muted); line-height: 1.55; font-size: 1.02rem; }
    .steps {
      display: grid; gap: 0.45rem; margin: 1.25rem 0 1.5rem; padding: 0; list-style: none;
      counter-reset: step;
    }
    .steps li {
      counter-increment: step; display: flex; gap: 0.7rem; align-items: flex-start;
      color: var(--muted); font-size: 0.95rem; line-height: 1.4;
    }
    .steps li::before {
      content: counter(step); flex: 0 0 1.5rem; height: 1.5rem;
      border-radius: 999px; background: var(--accent); color: #fff;
      font-size: 0.8rem; font-weight: 700; display: grid; place-items: center;
    }
    form {
      background: var(--panel); border: 1px solid var(--border);
      border-radius: 18px; padding: 1.25rem; display: grid; gap: 1.1rem;
      box-shadow: var(--shadow);
    }
    .field { display: grid; gap: 0.4rem; }
    .field > span { font-weight: 600; font-size: 0.95rem; }
    .hint { color: var(--muted); font-size: 0.85rem; line-height: 1.4; }
    input[type=file], select {
      width: 100%; padding: 0.75rem 0.85rem; border-radius: 10px;
      border: 1px solid var(--border); background: #fff; color: var(--text);
      font: inherit;
    }
    .grid2 {
      display: grid; gap: 1rem;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    }
    .options {
      display: grid; gap: 0.75rem; padding: 0.9rem 1rem;
      background: #f7f4ec; border-radius: 12px; border: 1px solid var(--border);
    }
    .check {
      display: grid; grid-template-columns: auto 1fr; gap: 0.55rem 0.7rem;
      align-items: start; cursor: pointer;
    }
    .check input { margin-top: 0.2rem; width: 1.05rem; height: 1.05rem; }
    .check strong { display: block; font-size: 0.95rem; }
    .check small { display: block; color: var(--muted); margin-top: 0.15rem; line-height: 1.35; }
    button#go {
      justify-self: stretch; padding: 0.9rem 1.2rem; border: 0; border-radius: 12px;
      background: var(--accent); color: #fff; font: inherit; font-weight: 700;
      font-size: 1.02rem; cursor: pointer;
    }
    button#go:hover { filter: brightness(1.05); }
    button#go:disabled { opacity: 0.55; cursor: wait; }
    .panel {
      margin-top: 1.25rem; padding: 1.1rem 1.15rem; border-radius: 14px;
      border: 1px solid var(--border); background: var(--panel); box-shadow: var(--shadow);
    }
    .panel h2 { margin: 0 0 0.65rem; font-size: 1rem; }
    #status {
      margin: 0; white-space: pre-wrap; color: var(--muted);
      font-size: 0.95rem; line-height: 1.5;
    }
    #status.err { color: var(--danger); }
    #status.ok { color: var(--accent); font-weight: 600; }
    #link { margin-top: 0.85rem; }
    a.out {
      display: inline-flex; align-items: center; justify-content: center;
      padding: 0.7rem 1rem; border-radius: 10px; background: #1c2420; color: #fff;
      font-weight: 700; text-decoration: none;
    }
    footer {
      margin-top: 1.75rem; color: var(--muted); font-size: 0.85rem; line-height: 1.45;
    }
  </style>
</head>
<body>
  <main>
    <header>
      <div class="eyebrow">Chỉ chạy trên máy của bạn</div>
      <h1>Dịch video Trung → Việt</h1>
      <p class="lead">Chọn video có sẵn trên máy. Ứng dụng sẽ tạo phụ đề tiếng Việt; bạn có thể bật thêm lồng tiếng.</p>
    </header>

    <ol class="steps">
      <li>Chọn file video (MP4, MOV, MKV hoặc WEBM).</li>
      <li>Chọn tốc độ xử lý và có muốn lồng tiếng hay không.</li>
      <li>Bấm bắt đầu, chờ xong rồi tải video kết quả.</li>
    </ol>

    <form id="form">
      <label class="field">
        <span>1. Video cần dịch</span>
        <input id="video" name="video" type="file" accept=".mp4,.mov,.mkv,.webm,video/*" required />
        <span class="hint">Dùng video bạn có quyền xử lý. Không tải lên internet.</span>
      </label>

      <div class="grid2">
        <label class="field">
          <span>2. Tốc độ nhận dạng giọng nói</span>
          <select id="model" name="model">
            <option value="tiny">Rất nhanh (chất lượng thấp hơn)</option>
            <option value="base">Nhanh</option>
            <option value="small" selected>Cân bằng (khuyên dùng)</option>
            <option value="medium">Chậm hơn, chính xác hơn</option>
          </select>
        </label>
        <label class="field">
          <span>3. Chạy trên</span>
          <select id="device" name="device">
            <option value="auto" selected>Tự động chọn</option>
            <option value="cpu">Chỉ CPU</option>
            <option value="cuda">GPU (nếu máy có)</option>
          </select>
        </label>
      </div>

      <div class="options" aria-label="Tùy chọn âm thanh">
        <span style="font-weight:600">4. Âm thanh đầu ra</span>
        <label class="check">
          <input id="dub" type="checkbox" />
          <span>
            <strong>Lồng tiếng Việt — giữ nhạc nền</strong>
            <small>Tách lời gốc / nhạc (Demucs), thay lời bằng tiếng Việt, giữ nhạc &amp; hiệu ứng.</small>
          </span>
        </label>
        <label class="check">
          <input id="replace" type="checkbox" />
          <span>
            <strong>Thay toàn bộ âm thanh bằng lồng tiếng</strong>
            <small>Bỏ cả nhạc nền gốc. Chỉ còn giọng Việt + phụ đề.</small>
          </span>
        </label>
        <label class="check">
          <input id="duck" type="checkbox" />
          <span>
            <strong>Không tách nhạc — chỉ làm nhỏ cả tiếng gốc</strong>
            <small>Nhanh hơn nhưng lời gốc có thể còn nghe được dưới giọng Việt.</small>
          </span>
        </label>
      </div>

      <button id="go" type="submit">Bắt đầu dịch video</button>
    </form>

    <section class="panel" aria-live="polite">
      <h2>Tiến trình</h2>
      <p id="status">Chưa bắt đầu. Chọn video rồi bấm “Bắt đầu dịch video”.</p>
      <div id="link"></div>
    </section>

    <footer>
      Video kết quả lưu trong thư mục <code>output</code> của dự án.
      Mọi bước xử lý đều ở máy bạn (địa chỉ cục bộ 127.0.0.1).
    </footer>
  </main>
  <script>
    const form = document.getElementById('form');
    const statusEl = document.getElementById('status');
    const linkEl = document.getElementById('link');
    const go = document.getElementById('go');
    const dubEl = document.getElementById('dub');
    const replaceEl = document.getElementById('replace');
    const duckEl = document.getElementById('duck');
    let timer = null;

    const STAGE_VI = {
      queued: 'Đang chờ xử lý',
      validate: 'Đang kiểm tra video',
      audio: 'Đang tách âm thanh',
      transcribe: 'Đang nhận dạng tiếng Trung',
      translate: 'Đang dịch sang tiếng Việt',
      subtitle: 'Đang tạo phụ đề',
      tts: 'Đang tạo giọng đọc tiếng Việt',
      separate: 'Đang tách nhạc nền / lời gốc',
      render: 'Đang ghép video cuối',
      done: 'Hoàn tất',
    };

    const STATUS_VI = {
      pending: 'Chờ chạy',
      running: 'Đang chạy',
      done: 'Xong',
      error: 'Lỗi',
    };

    function setStatus(text, cls) {
      statusEl.className = cls || '';
      statusEl.textContent = text;
    }

    function detailMessage(detail) {
      if (!detail) return 'Không rõ lỗi.';
      if (typeof detail === 'string') return detail;
      try { return JSON.stringify(detail); } catch (_) { return String(detail); }
    }

    async function poll(jobId) {
      const res = await fetch('/api/jobs/' + encodeURIComponent(jobId));
      const data = await res.json();
      if (!res.ok) throw new Error(detailMessage(data.detail) || 'Không đọc được tiến trình.');

      const statusVi = STATUS_VI[data.status] || data.status;
      const stageVi = STAGE_VI[data.stage] || data.stage || '—';
      const lines = [
        'Mã phiên: ' + data.job_id,
        'Trạng thái: ' + statusVi + (data.running ? ' (đang xử lý)' : ''),
        'Bước hiện tại: ' + stageVi,
      ];
      if (data.error) lines.push('Chi tiết lỗi: ' + data.error);
      if (data.output && data.status === 'done') lines.push('File kết quả đã sẵn sàng.');

      setStatus(
        lines.join('\\n'),
        data.status === 'error' ? 'err' : (data.status === 'done' ? 'ok' : '')
      );

      if (data.output_ready) {
        linkEl.innerHTML =
          '<a class="out" href="/api/jobs/' + encodeURIComponent(jobId) + '/output">' +
          'Tải video đã dịch</a>';
        go.disabled = false;
        if (timer) clearInterval(timer);
        return;
      }
      if (data.status === 'error') {
        go.disabled = false;
        if (timer) clearInterval(timer);
      }
    }

    dubEl.addEventListener('change', () => {
      if (!dubEl.checked) {
        replaceEl.checked = false;
        duckEl.checked = false;
      }
    });
    replaceEl.addEventListener('change', () => {
      if (replaceEl.checked) {
        dubEl.checked = true;
        duckEl.checked = false;
      }
    });
    duckEl.addEventListener('change', () => {
      if (duckEl.checked) {
        dubEl.checked = true;
        replaceEl.checked = false;
      }
    });

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const file = document.getElementById('video').files[0];
      if (!file) {
        setStatus('Hãy chọn một file video trước.', 'err');
        return;
      }
      if ((replaceEl.checked || duckEl.checked) && !dubEl.checked) {
        setStatus('Hãy bật “Lồng tiếng Việt” trước.', 'err');
        return;
      }

      linkEl.innerHTML = '';
      go.disabled = true;
      setStatus('Đang đưa video vào hàng xử lý…', '');

      const fd = new FormData();
      fd.append('video', file);
      fd.append('model', document.getElementById('model').value);
      fd.append('device', document.getElementById('device').value);
      fd.append('dub', dubEl.checked ? 'true' : 'false');
      fd.append('replace_audio', replaceEl.checked ? 'true' : 'false');
      fd.append('duck_original', duckEl.checked ? 'true' : 'false');

      try {
        const res = await fetch('/api/jobs', { method: 'POST', body: fd });
        const data = await res.json();
        if (!res.ok) throw new Error(detailMessage(data.detail) || 'Không bắt đầu được.');
        setStatus(
          'Đã nhận video.\\nMã phiên: ' + data.job_id + '\\nĐang xử lý, vui lòng chờ…',
          ''
        );
        if (timer) clearInterval(timer);
        timer = setInterval(() => {
          poll(data.job_id).catch((err) => setStatus(String(err.message || err), 'err'));
        }, 1500);
        await poll(data.job_id);
      } catch (err) {
        setStatus(String(err.message || err), 'err');
        go.disabled = false;
      }
    });
  </script>
</body>
</html>
"""


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Local douyin web UI (127.0.0.1 only)")
    parser.add_argument("--host", default=HOST, help="Bind host (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=PORT, help=f"Port (default {PORT})")
    args = parser.parse_args(argv)

    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        print(
            "Refusing to bind non-local host. Use 127.0.0.1 only for MVP.",
            flush=True,
        )
        return 2

    config.ensure_directories()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    import uvicorn

    app = create_app()
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
