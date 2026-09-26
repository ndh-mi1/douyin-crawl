"""Local web UI (Phase 10) — FastAPI on 127.0.0.1 only."""

import asyncio
import logging
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import config
from core.errors import AppError, DouyinSourceError, PipelineError
from core.pipeline import (
    JobStatus,
    continue_pipeline,
    create_job_paths,
    make_job_id,
    read_status,
    run_pipeline,
    write_status,
)
from core.transcriber import TranscriptSegment, segments_from_json
import shutil
from core.account import (
    get_or_create_account,
    get_account_by_token,
    consume_credit,
    register_account,
    authenticate_account,
)
from core.job_queue import web_queue, cleanup_expired_jobs
from core.payos import (
    CREDIT_PACKAGES,
    create_payment_link,
    handle_webhook_payment,
)

logger = logging.getLogger(__name__)



HOST = "127.0.0.1"
PORT = 8765
MAX_UPLOAD_BYTES = 500 * 1024 * 1024  # 500 MiB soft limit


def _read_job_status(job_id: str) -> JobStatus:
    """Load one job's status.json, rejecting anything but a plain job id."""
    from fastapi import HTTPException

    if Path(job_id).name != job_id or ".." in job_id:
        raise HTTPException(status_code=400, detail="Invalid job_id")
    status_path = config.JOBS_DIR / job_id / "status.json"
    if not status_path.is_file():
        raise HTTPException(status_code=404, detail="Job not found")
    return read_status(status_path)


def _publish_assets(status: JobStatus) -> dict[str, Any]:
    """Cover image and Reels parts recorded by the publish stage, if still present."""
    import json

    arts = status.artifacts or {}
    cover_raw = str(arts.get("cover") or "").strip()
    cover_ready = bool(cover_raw and Path(cover_raw).is_file())

    parts: list[dict[str, Any]] = []
    raw_parts = str(arts.get("parts") or "").strip()
    if raw_parts:
        try:
            listed = json.loads(raw_parts)
        except json.JSONDecodeError:
            listed = []
        if isinstance(listed, list):
            for index, item in enumerate(listed, start=1):
                path = Path(str(item))
                if path.is_file():
                    parts.append(
                        {
                            "index": index,
                            "name": path.name,
                            "url": f"/api/jobs/{status.job_id}/parts/{index}",
                        }
                    )
    return {
        "cover_ready": cover_ready,
        "cover_url": f"/api/jobs/{status.job_id}/cover" if cover_ready else None,
        "cover_title": arts.get("cover_title") or "",
        "parts": parts,
    }


def _publish_part_path(status: JobStatus, index: int) -> Path | None:
    import json

    raw = str((status.artifacts or {}).get("parts") or "").strip()
    if not raw:
        return None
    try:
        listed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(listed, list) or index < 1 or index > len(listed):
        return None
    path = Path(str(listed[index - 1]))
    return path if path.is_file() else None


def _parse_updated_at(raw: str) -> float:
    text = (raw or "").strip()
    if not text:
        return time.time()
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return time.time()


def _job_stale_threshold(stage: str | None) -> int:
    key = (stage or "").strip().lower()
    mapping = {
        "transcribe": config.JOB_STALE_SECS_TRANSCRIBE,
        "separate": config.JOB_STALE_SECS_SEPARATE,
        "tts": config.JOB_STALE_SECS_TTS,
        "render": config.JOB_STALE_SECS_RENDER,
    }
    return mapping.get(key, config.JOB_STALE_SECS_DEFAULT)


def _is_playable(path: Path) -> bool:
    """True when FFmpeg can read a duration, i.e. the file was fully written."""
    from core.errors import FFmpegError
    from core.ffmpeg_utils import get_media_duration

    if not path.is_file() or path.stat().st_size == 0:
        return False
    try:
        return get_media_duration(path) > 0
    except FFmpegError:
        return False


INTERRUPTED_ERROR = (
    "Web UI khởi động lại giữa chừng nên job này dừng. "
    "FFmpeg có thể vẫn đang ghi nốt file — bấm Làm mới sau vài phút, "
    "nếu vẫn báo lỗi thì chạy lại video."
)


def _settle_interrupted_job(status_path: Path, status: JobStatus) -> bool:
    """
    Decide what became of a job whose worker thread died with the server.

    Nothing will ever update its status.json again, so it would otherwise sit
    at "running" forever. FFmpeg is a child process that often keeps writing
    after the restart, so a playable output means the job really did finish.
    Returns True when ``status`` was changed and should be written back.
    """
    planned = status.output or status.artifacts.get("planned_output")
    output = Path(planned) if planned else None
    if output and _is_playable(output):
        status.output = str(output)
        status.artifacts["output"] = str(output)
        status.status = "done"
        status.stage = "done"
        status.progress = 100.0
        status.error = None
        logger.info("Recovered finished job %s after restart", status.job_id)
        return True
    if status.status == "error" and status.error == INTERRUPTED_ERROR:
        # Still unreadable: FFmpeg is mid-write or the render never completed.
        return False
    status.status = "error"
    status.error = INTERRUPTED_ERROR
    logger.info("Marked interrupted job %s as error", status.job_id)
    return True


def _job_live_fields(status: JobStatus, running: bool) -> dict[str, Any]:
    secs = max(0, int(time.time() - _parse_updated_at(status.updated_at)))
    threshold = _job_stale_threshold(status.stage)
    active = running or status.status == "running"
    stale = (
        active
        and status.status not in {"done", "error", "waiting_review"}
        and secs > threshold
    )
    if status.status == "error":
        live_state = "error"
    elif status.status == "waiting_review":
        live_state = "review"
    elif status.status == "done":
        live_state = "done"
    elif stale:
        live_state = "stale"
    elif active:
        live_state = "running"
    else:
        live_state = "idle"
    out: dict[str, Any] = {
        "seconds_since_update": secs,
        "stale": stale,
        "stale_threshold_s": threshold,
        "live_state": live_state,
    }
    gemini_warn = (status.artifacts or {}).get("gemini_warning")
    if gemini_warn:
        out["gemini_warning"] = gemini_warn
    return out


def _safe_filename(name):
    base = Path(name or "upload.mp4").name
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") or "upload.mp4"
    return base[:120]


def _truthy(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _require_web_pipeline() -> None:
    """Block cloud web pipeline when App-only mode is on."""
    if getattr(config, "WEB_PIPELINE_ENABLED", True):
        return
    raise HTTPException(
        status_code=403,
        detail={
            "code": "web_pipeline_disabled",
            "message": (
                "Xử lý video chỉ chạy trên Windows App (máy của bạn). "
                "Tải App tại trang chủ hoặc /api/app/download — Web chỉ dùng để giới thiệu và nạp phút."
            ),
            "download_url": "/api/app/download",
        },
    )


def _optional_float(value: str) -> float | None:
    raw = (value or "").strip()
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _job_mix_artifacts(
    *,
    quality_preset: str = "",
    music_bed_volume: str = "",
    dub_tts_volume: str = "",
    duck_original_volume: str = "",
    cover_old_subs: str = "",
    cover_top: str = "",
    cover_bottom: str = "",
) -> dict[str, str]:
    """Build optional per-job mix/TTS overrides stored in status.artifacts."""
    arts: dict[str, str] = {}
    preset = (quality_preset or "").strip().lower()
    if preset in {"fast", "nhanh"}:
        arts["whisper_beam"] = str(config.WHISPER_BEAM_SIZE_FAST)
        arts["whisper_vad"] = "0"
        arts["skip_gemini_polish"] = "true"
        arts["cover_old_subs"] = "0"
        arts["quality_preset"] = "fast"
    elif preset in {"quality", "xịn", "xin"}:
        arts["whisper_beam"] = str(config.WHISPER_BEAM_SIZE_QUALITY)
        arts["tts_edge_rate"] = config.TTS_EDGE_RATE_QUALITY
        arts["quality_preset"] = "quality"
    elif preset in {"standard", "chuẩn", "chuan"}:
        arts["whisper_beam"] = str(config.WHISPER_BEAM_SIZE)
        arts["cover_old_subs"] = "0"
        arts["quality_preset"] = "standard"
    elif preset in {"subs", "sub"}:
        arts["whisper_beam"] = str(config.WHISPER_BEAM_SIZE)
        arts["cover_old_subs"] = "0"
        arts["quality_preset"] = "subs"
    elif preset:
        arts["quality_preset"] = preset
    bed = _optional_float(music_bed_volume)
    if bed is not None:
        arts["music_bed_volume"] = str(max(0.0, min(1.5, bed)))
    dvol = _optional_float(dub_tts_volume)
    if dvol is not None:
        arts["dub_tts_volume"] = str(max(0.0, min(3.0, dvol)))
    ovol = _optional_float(duck_original_volume)
    if ovol is not None:
        arts["duck_original_volume"] = str(max(0.0, min(1.0, ovol)))

    if cover_old_subs != "":
        arts["cover_old_subs"] = "1" if _truthy(cover_old_subs) else "0"

    ctop = _optional_float(cover_top)
    if ctop is not None:
        arts["cover_top"] = f"{max(0.0, min(0.98, ctop)):.4f}"
    cbot = _optional_float(cover_bottom)
    if cbot is not None:
        arts["cover_bottom"] = f"{max(0.02, min(1.0, cbot)):.4f}"

    return arts



def _parse_audio_mode(audio_mode: str, dub: str, replace_audio: str, duck_original: str):
    mode = (audio_mode or "").strip().lower()
    if mode in {"subs", "subtitle", "subtitles", "none"}:
        return False, False, False, False
    if mode in {"replace", "replace_audio"}:
        return True, True, False, False
    # Default dubbing rides over the original audio; Demucs separation is opt-in
    # because its music bed sounded buzzy and cost ~20 min per clip.
    if mode in {"duck", "duck_original", "dub", ""}:
        if mode == "" and dub and not _truthy(dub):
            return False, False, False, False
        return True, False, True, False
    if mode in {"keep_music", "music"}:
        return True, False, False, True
    dub_flag = _truthy(dub)
    replace_flag = _truthy(replace_audio)
    duck_flag = _truthy(duck_original)
    keep_music_flag = bool(dub_flag and not replace_flag and not duck_flag)
    return dub_flag, replace_flag, duck_flag, keep_music_flag


def create_app():
    from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
    from fastapi.responses import FileResponse, HTMLResponse

    app = FastAPI(title="douyin local UI", docs_url=None, redoc_url=None)
    from starlette.middleware.cors import CORSMiddleware

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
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
        pause_for_review,
        pipeline_fn=None,
    ):
        fn = pipeline_fn or run_pipeline
        try:
            fn(
                video_path,
                dub=dub,
                keep_music=keep_music,
                replace_audio=replace_audio,
                duck_original=duck_original,
                model=model,
                device=device,
                output_path=output_path,
                job_id=job_id,
                pause_for_review=pause_for_review,
            )
        except AppError as exc:
            logger.error("Job %s failed: %s", job_id, exc)
        except Exception:  # noqa: BLE001
            logger.exception("Job %s crashed", job_id)
        finally:
            with lock:
                running.discard(job_id)

    def _continue_job(job_id, segments, continue_fn=None):
        fn = continue_fn or continue_pipeline
        try:
            fn(job_id, segments=segments)
        except AppError as exc:
            logger.error("Job %s continue failed: %s", job_id, exc)
        except Exception:  # noqa: BLE001
            logger.exception("Job %s continue crashed", job_id)
        finally:
            with lock:
                running.discard(job_id)

    _FRONTEND_OUT = Path(__file__).resolve().parent / "frontend" / "out"

    if _FRONTEND_OUT.is_dir() and (_FRONTEND_OUT / "_next").is_dir():
        from starlette.staticfiles import StaticFiles

        app.mount("/_next", StaticFiles(directory=str(_FRONTEND_OUT / "_next")), name="next_static")

    @app.get("/demo.mp4")
    def serve_demo_video():
        p = _FRONTEND_OUT / "demo.mp4"
        if not p.is_file():
            p = config.OUTPUT_DIR / "dy_7679664481349176616_vi.mp4"
        if not p.is_file():
            candidates = sorted(config.OUTPUT_DIR.glob("*.mp4"), key=lambda x: x.stat().st_mtime, reverse=True)
            if candidates:
                p = candidates[0]
            else:
                raise HTTPException(status_code=404, detail="Demo video not found")
        return FileResponse(path=p, media_type="video/mp4", content_disposition_type="inline")

    @app.get("/demo_cover.jpg")
    def serve_demo_cover_static():
        p = _FRONTEND_OUT / "demo_cover.jpg"
        if not p.is_file():
            p = config.OUTPUT_DIR / "reels" / "dy_7679664481349176616_vi" / "cover.jpg"
        if not p.is_file():
            candidates = sorted(config.OUTPUT_DIR.glob("reels/**/cover.jpg"), key=lambda x: x.stat().st_mtime, reverse=True)
            if candidates:
                p = candidates[0]
            else:
                raise HTTPException(status_code=404, detail="Demo cover not found")
        return FileResponse(path=p, media_type="image/jpeg", content_disposition_type="inline")

    @app.get("/", response_class=HTMLResponse)
    def index():
        p = _FRONTEND_OUT / "index.html"
        if not p.is_file():
            raise HTTPException(status_code=503, detail="Next.js build missing. Please run `npm run build` in frontend/.")
        return p.read_text(encoding="utf-8")

    @app.get("/dich-le", response_class=HTMLResponse)
    @app.get("/dich-le/", response_class=HTMLResponse)
    def next_dich_le():
        p = _FRONTEND_OUT / "dich-le" / "index.html"
        if not p.is_file():
            raise HTTPException(status_code=503, detail="Next.js build missing. Please run `npm run build` in frontend/.")
        return p.read_text(encoding="utf-8")

    @app.get("/kenh", response_class=HTMLResponse)
    @app.get("/kenh/", response_class=HTMLResponse)
    @app.get("/kenh-next", response_class=HTMLResponse)
    @app.get("/kenh-next/", response_class=HTMLResponse)
    def next_kenh():
        p = _FRONTEND_OUT / "kenh" / "index.html"
        if not p.is_file():
            raise HTTPException(status_code=503, detail="Next.js build missing. Please run `npm run build` in frontend/.")
        return p.read_text(encoding="utf-8")

    @app.get("/kho-video", response_class=HTMLResponse)
    @app.get("/kho-video/", response_class=HTMLResponse)
    def next_kho_video():
        p = _FRONTEND_OUT / "kho-video" / "index.html"
        if not p.is_file():
            p = _FRONTEND_OUT / "kho-video.html"
        if not p.is_file():
            raise HTTPException(status_code=503, detail="Next.js build missing. Please run `npm run build` in frontend/.")
        return p.read_text(encoding="utf-8")

    @app.get("/terms", response_class=HTMLResponse)
    @app.get("/terms/", response_class=HTMLResponse)
    def next_terms():
        p = _FRONTEND_OUT / "terms" / "index.html"
        if not p.is_file():
            p = _FRONTEND_OUT / "terms.html"
        if not p.is_file():
            raise HTTPException(status_code=503, detail="Next.js terms page missing.")
        return p.read_text(encoding="utf-8")

    @app.get("/privacy", response_class=HTMLResponse)
    @app.get("/privacy/", response_class=HTMLResponse)
    def next_privacy():
        p = _FRONTEND_OUT / "privacy" / "index.html"
        if not p.is_file():
            p = _FRONTEND_OUT / "privacy.html"
        if not p.is_file():
            raise HTTPException(status_code=503, detail="Next.js privacy page missing.")
        return p.read_text(encoding="utf-8")

    @app.get("/refund", response_class=HTMLResponse)
    @app.get("/refund/", response_class=HTMLResponse)
    def next_refund():
        p = _FRONTEND_OUT / "refund" / "index.html"
        if not p.is_file():
            p = _FRONTEND_OUT / "refund.html"
        if not p.is_file():
            raise HTTPException(status_code=503, detail="Next.js refund page missing.")
        return p.read_text(encoding="utf-8")

    @app.get("/next", response_class=HTMLResponse)
    @app.get("/next/", response_class=HTMLResponse)
    def next_home():
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/", status_code=302)


    @app.get("/favicon.ico")
    def favicon():
        p = _FRONTEND_OUT / "favicon.ico"
        if not p.is_file():
            p = config.PROJECT_ROOT / "assets" / "app.ico"
        if not p.is_file():
            raise HTTPException(status_code=404, detail="Icon missing")
        return FileResponse(path=p, media_type="image/x-icon")

    @app.get("/icon.png")
    def brand_icon():
        p = _FRONTEND_OUT / "icon.png"
        if not p.is_file():
            p = config.PROJECT_ROOT / "assets" / "app.png"
        if not p.is_file():
            raise HTTPException(status_code=404, detail="Icon missing")
        return FileResponse(path=p, media_type="image/png")

    @app.get("/apple-icon.png")
    def apple_brand_icon():
        p = _FRONTEND_OUT / "apple-icon.png"
        if not p.is_file():
            p = _FRONTEND_OUT / "icon.png"
        if not p.is_file():
            raise HTTPException(status_code=404, detail="Icon missing")
        return FileResponse(path=p, media_type="image/png")

    @app.get("/index.txt")
    def serve_root_txt():
        target = _FRONTEND_OUT / "index.txt"
        if target.is_file():
            return FileResponse(path=target, media_type="text/plain; charset=utf-8")
        raise HTTPException(status_code=404, detail="Not found")

    @app.get("/{page}/index.txt")
    def serve_page_index_txt(page: str):
        target = _FRONTEND_OUT / page / "index.txt"
        if not target.is_file():
            target = _FRONTEND_OUT / f"{page}.txt"
        if target.is_file():
            return FileResponse(path=target, media_type="text/plain; charset=utf-8")
        raise HTTPException(status_code=404, detail="Not found")

    @app.get("/assets/{name}")
    def asset_file(name: str):
        safe = Path(name).name
        path = config.PROJECT_ROOT / "assets" / safe
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Asset not found")
        media = "image/png" if path.suffix.lower() == ".png" else "application/octet-stream"
        if path.suffix.lower() == ".ico":
            media = "image/x-icon"
        return FileResponse(path=path, media_type=media)

    @app.get("/api/health")
    def health():
        from core.system_health import collect_system_health

        snap = collect_system_health()
        body = snap.as_dict()
        body.update(
            {
                "ok": snap.ffmpeg_ok,
                "host": HOST,
                "port": PORT,
                "web_pipeline_enabled": bool(getattr(config, "WEB_PIPELINE_ENABLED", True)),
                "credit_unit": "minute",
                "free_minutes": int(getattr(config, "FREE_MINUTES", 10) or 10),
                "features": ["douyin_ingest", "library", "quality_presets", "channel_feed", "gemini_polish"],
            }
        )
        return body

    def _job_urls(job_id: str) -> dict:
        return {
            "job_id": job_id,
            "status_url": f"/api/jobs/{job_id}",
            "transcript_url": f"/api/jobs/{job_id}/transcript",
            "continue_url": f"/api/jobs/{job_id}/continue",
            "output_url": f"/api/jobs/{job_id}/output",
            "source_url": f"/api/jobs/{job_id}/source",
        }

    def _enqueue_local_video(
        source_path: Path,
        *,
        stem: str,
        dub_flag: bool,
        replace_flag: bool,
        duck_flag: bool,
        keep_music_flag: bool,
        model: str,
        device: str,
        pause_flag: bool,
        extra_artifacts: dict | None = None,
        mix_artifacts: dict | None = None,
        account_token: str | None = None,
    ) -> dict:
        """Copy a local video into a new job dir and enqueue into WebJobQueue."""
        config.ensure_directories()
        job_id = make_job_id(stem)
        try:
            paths = create_job_paths(stem, job_id=job_id)
        except PipelineError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        suffix = source_path.suffix.lower() or ".mp4"
        if suffix not in config.SUPPORTED_VIDEO_EXTENSIONS:
            suffix = ".mp4"
        dest_name = _safe_filename(f"{stem}{suffix}")
        upload_path = paths.root / dest_name
        try:
            shutil.copy2(source_path, upload_path)
        except OSError as exc:
            raise HTTPException(
                status_code=500, detail=f"Failed to stage video: {exc}"
            ) from exc

        artifacts = {
            "job_dir": str(paths.root),
            "upload": str(upload_path),
            "planned_output": str(paths.output),
            "source": str(source_path),
            "account_token": str(account_token or ""),
        }
        if extra_artifacts:
            artifacts.update(extra_artifacts)
        if mix_artifacts:
            artifacts.update(mix_artifacts)

        status = JobStatus(
            job_id=job_id,
            status="pending",
            stage="queued",
            progress=0.0,
            input=str(upload_path),
            dub=dub_flag,
            replace_audio=replace_flag,
            keep_music=keep_music_flag,
            duck_original=duck_flag,
            model=model,
            device=device,
            artifacts=artifacts,
        )
        write_status(paths.status_path, status)

        pipeline_fn = run_pipeline

        def runner():
            with lock:
                running.add(job_id)
            _run_job(
                job_id=job_id,
                video_path=upload_path,
                dub=dub_flag,
                keep_music=keep_music_flag,
                replace_audio=replace_flag,
                duck_original=duck_flag,
                model=(model or config.WHISPER_MODEL).strip(),
                device=(device or config.WHISPER_DEVICE).strip(),
                output_path=paths.output,
                pause_for_review=pause_flag,
                pipeline_fn=pipeline_fn,
            )

        pos = web_queue.enqueue(job_id, runner, account_token=account_token)
        urls = _job_urls(job_id)
        urls["queue_position"] = pos
        return urls

    def _library_include(
        status: JobStatus,
        *,
        out_ready: bool,
        is_running: bool,
        stale: bool,
    ) -> bool:
        """Hide finished jobs whose output file was deleted."""
        if out_ready or status.status == "waiting_review":
            return True
        if is_running or stale:
            return True
        if status.status in {"running", "pending"}:
            return True
        return False

    @app.get("/api/glossary")
    def get_glossary():
        from core.translator_glossary import load_glossary

        user_path = config.GLOSSARY_USER_FILE
        user_only: dict[str, str] = {}
        if user_path.is_file():
            try:
                import json

                data = json.loads(user_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    user_only = {str(k): str(v) for k, v in data.items()}
            except (OSError, json.JSONDecodeError):
                user_only = {}
        return {
            "merged": load_glossary(),
            "user": user_only,
            "user_path": str(user_path),
        }

    @app.post("/api/glossary")
    async def save_glossary(body: dict = Body(...)):
        import json

        entries = body.get("entries")
        if not isinstance(entries, dict):
            raise HTTPException(status_code=400, detail="entries must be a JSON object")
        cleaned: dict[str, str] = {}
        for key, value in entries.items():
            src = str(key).strip()
            dst = str(value).strip()
            if src and dst:
                cleaned[src] = dst
        path = config.GLOSSARY_USER_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            path.write_text(
                json.dumps(cleaned, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            raise HTTPException(status_code=500, detail=f"Cannot write glossary: {exc}") from exc
        return {"ok": True, "count": len(cleaned), "path": str(path)}

    def _library_items() -> list[dict]:
        """Recent jobs with previewable output (done) or in-progress status."""
        config.ensure_directories()
        items: list[dict] = []
        if not config.JOBS_DIR.is_dir():
            return items
        dirs = sorted(
            (p for p in config.JOBS_DIR.iterdir() if p.is_dir()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for job_dir in dirs[:80]:
            status_path = job_dir / "status.json"
            if not status_path.is_file():
                continue
            try:
                status = read_status(status_path)
            except PipelineError:
                continue
            if status.status == "error" and status.error == INTERRUPTED_ERROR:
                if _settle_interrupted_job(status_path, status):
                    write_status(status_path, status)
            out_ready = bool(
                status.output
                and Path(status.output).is_file()
                and status.status == "done"
            )
            with lock:
                is_running = status.job_id in running
            live = _job_live_fields(status, is_running)
            stale_dead = (
                status.status in {"running", "pending"}
                and not is_running
                and status.status != "waiting_review"
            )
            if not _library_include(
                status,
                out_ready=out_ready,
                is_running=is_running,
                stale=stale_dead,
            ):
                continue
            arts = status.artifacts or {}
            items.append(
                {
                    "job_id": status.job_id,
                    "status": status.status,
                    "stage": status.stage,
                    "progress": status.progress,
                    "input": status.input,
                    "output": status.output if out_ready else None,
                    "output_ready": out_ready,
                    "review_ready": status.status == "waiting_review",
                    "running": is_running,
                    "stale": stale_dead or live["stale"],
                    "live_state": live["live_state"],
                    "seconds_since_update": live["seconds_since_update"],
                    "status_url": f"/api/jobs/{status.job_id}",
                    "output_url": f"/api/jobs/{status.job_id}/output" if out_ready else None,
                    "douyin_id": arts.get("douyin_video_id"),
                    "title": arts.get("douyin_title"),
                    "channel_id": arts.get("channel_id") or arts.get("feed_channel_id"),
                    "channel_name": arts.get("channel_name") or arts.get("feed_channel_name"),
                    "created_at": status.created_at,
                    **_publish_assets(status),
                }
            )
        return items

    @app.get("/api/library")
    def list_library(channel_id: str = ""):
        """
        Jobs for one channel, or unassigned, or all.
        ``channel_id=none`` or ``channel_id=unassigned`` returns unassigned videos.
        ``channel_id=all`` or empty returns all items.
        """
        items = _library_items()
        wanted = (channel_id or "").strip()
        if wanted in {"none", "unassigned"}:
            items = [x for x in items if not x.get("channel_id")]
        elif wanted and wanted != "all":
            items = [x for x in items if x.get("channel_id") == wanted]
        return {"items": items}

    @app.post("/api/library/{job_id}/move")
    async def move_library_item(job_id: str, body: dict = Body(...)):
        from core.channel_feed import load_feed_config

        if Path(job_id).name != job_id or ".." in job_id:
            raise HTTPException(status_code=400, detail="Mã video không hợp lệ.")
        status_path = config.JOBS_DIR / job_id / "status.json"
        if not status_path.is_file():
            raise HTTPException(status_code=404, detail="Video không tồn tại.")
        status = read_status(status_path)
        data = body if isinstance(body, dict) else {}
        target_channel_id = str(data.get("channel_id") or "").strip()
        target_channel_name = str(data.get("channel_name") or "").strip()

        if target_channel_id:
            cfg = load_feed_config()
            ch = cfg.channel_by_id(target_channel_id)
            if ch:
                target_channel_name = ch.label

        status.artifacts = status.artifacts or {}
        status.artifacts["channel_id"] = target_channel_id
        status.artifacts["channel_name"] = target_channel_name
        write_status(status_path, status)
        return {
            "ok": True,
            "job_id": job_id,
            "channel_id": target_channel_id,
            "channel_name": target_channel_name,
        }

    @app.delete("/api/library/{job_id}")
    def delete_library_item(job_id: str):
        if Path(job_id).name != job_id or ".." in job_id:
            raise HTTPException(status_code=400, detail="Mã video không hợp lệ.")
        status_path = config.JOBS_DIR / job_id / "status.json"
        if not status_path.is_file():
            raise HTTPException(status_code=404, detail="Video không tồn tại.")
        try:
            status = read_status(status_path)
            if status.output and Path(status.output).is_file():
                try:
                    Path(status.output).unlink(missing_ok=True)
                except Exception as exc:
                    logger.warning("Could not delete output %s: %s", status.output, exc)

            arts = status.artifacts or {}
            douyin_id = arts.get("douyin_video_id") or Path(job_id).stem
            for p in [
                config.OUTPUT_DIR / "reels" / f"dy_{douyin_id}_vi",
                config.OUTPUT_DIR / "reels" / f"{job_id}_vi",
            ]:
                if p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)
        except Exception as exc:
            logger.warning("Error cleaning up media for job %s: %s", job_id, exc)

        job_dir = config.JOBS_DIR / job_id
        if job_dir.is_dir():
            shutil.rmtree(job_dir, ignore_errors=True)
        return {"ok": True, "deleted": job_id}

    @app.post("/api/douyin/ingest")
    async def douyin_ingest(
        request: Request,
        url: str = Form(...),
        limit: str = Form(""),
        force: str = Form("false"),
        audio_mode: str = Form("duck"),
        dub: str = Form(""),
        replace_audio: str = Form("false"),
        duck_original: str = Form("false"),
        model: str = Form(config.WHISPER_MODEL),
        device: str = Form(config.WHISPER_DEVICE),
        pause_for_review: str = Form("false"),
        quality_preset: str = Form(""),
        music_bed_volume: str = Form(""),
        dub_tts_volume: str = Form(""),
        duck_original_volume: str = Form(""),
        cover_old_subs: str = Form(""),
        cover_top: str = Form(""),
        cover_bottom: str = Form(""),
        channel_id: str = Form(""),
        channel_name: str = Form(""),
        channel_avatar: UploadFile = File(None),
        watermark_pos: str = Form("top_center"),
        voice: str = Form("vi-VN-NamMinhNeural"),
        voice_style: str = Form("default"),
        subtitle_preset: str = Form("classic_white"),
        gemini_model: str = Form("gemini-3.6-flash"),
        gemini_api_key: str = Form(""),
        account_token: str = Form(""),
        disclaimer_accepted: str = Form("true"),
    ):
        _require_web_pipeline()
        from core.douyin_source import extract_douyin_urls, ingest_douyin_url

        if (disclaimer_accepted or "").strip().lower() in {"0", "false", "no"}:
            raise HTTPException(
                status_code=400,
                detail="Bạn phải đồng ý với cam kết trách nhiệm nội dung trước khi thực hiện.",
            )

        tok = (account_token or "").strip() or request.headers.get("x-account-token") or ""
        acc = get_or_create_account(token=tok or None)
        if not acc.can_process():
            raise HTTPException(
                status_code=402,
                detail="Tài khoản đã hết phút miễn phí và phút đã nạp. Vui lòng nạp thêm để tiếp tục.",
            )

        paste = (url or "").strip()
        if not paste:
            raise HTTPException(status_code=400, detail="Missing Douyin URL")
        raw_urls = extract_douyin_urls(paste)
        if not raw_urls:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Không tìm thấy link Douyin thật "
                    "(cần https://…douyin.com/… trong đoạn dán)."
                ),
            )

        try:
            lim = int((limit or "").strip() or config.DOUYIN_DEFAULT_LIMIT)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid limit") from exc
        lim = max(1, min(lim, 20))

        dub_flag, replace_flag, duck_flag, keep_music_flag = _parse_audio_mode(
            audio_mode, dub, replace_audio, duck_original
        )
        if (replace_flag or duck_flag) and not dub_flag:
            raise HTTPException(
                status_code=400,
                detail="replace_audio/duck_original requires dub=true",
            )
        pause_flag = False
        force_flag = _truthy(force)
        mix_arts = _job_mix_artifacts(
            quality_preset=quality_preset,
            music_bed_volume=music_bed_volume,
            dub_tts_volume=dub_tts_volume,
            duck_original_volume=duck_original_volume,
            cover_old_subs=cover_old_subs,
            cover_top=cover_top,
            cover_bottom=cover_bottom,
        )

        avatar_saved_path = ""
        if channel_avatar and channel_avatar.filename:
            try:
                av_bytes = await channel_avatar.read()
                if len(av_bytes) > 0:
                    av_dir = config.TEMP_DIR / "avatars"
                    av_dir.mkdir(parents=True, exist_ok=True)
                    av_ext = Path(channel_avatar.filename).suffix.lower() or ".png"
                    if av_ext not in {".png", ".jpg", ".jpeg", ".webp"}:
                        av_ext = ".png"
                    av_file = av_dir / f"av_{int(time.time() * 1000)}{av_ext}"
                    av_file.write_bytes(av_bytes)
                    avatar_saved_path = str(av_file)
            except Exception as exc:
                logger.warning("Could not save uploaded avatar: %s", exc)

        cid_clean = (channel_id or "").strip()
        cname_clean = (channel_name or "").strip()
        if cid_clean:
            from core.channel_feed import load_feed_config
            cfg = load_feed_config()
            ch = cfg.channel_by_id(cid_clean)
            if ch:
                if not cname_clean:
                    cname_clean = ch.label
                if not avatar_saved_path and ch.avatar_path and ch.avatar_path.is_file():
                    avatar_saved_path = str(ch.avatar_path)

        jobs: list[dict] = []
        last_error_msg = ""
        for target_url in raw_urls:
            try:
                acquired = await asyncio.to_thread(
                    ingest_douyin_url,
                    target_url,
                    limit=lim,
                    force=force_flag,
                )
            except (DouyinSourceError, AppError) as exc:
                logger.warning("Could not ingest url %s: %s", target_url, exc)
                last_error_msg = str(exc)
                continue
            except Exception as exc:
                logger.exception("Unexpected error ingesting %s: %s", target_url, exc)
                last_error_msg = str(exc)
                continue

            for item in acquired:
                path = Path(item.local_path)
                stem = f"dy_{item.meta.video_id or path.stem}"[:80]
                job = _enqueue_local_video(
                    path,
                    stem=stem,
                    dub_flag=dub_flag,
                    replace_flag=replace_flag,
                    duck_flag=duck_flag,
                    keep_music_flag=keep_music_flag,
                    model=model,
                    device=device,
                    pause_flag=pause_flag,
                    extra_artifacts={
                        "douyin_video_id": str(item.meta.video_id or ""),
                        "douyin_url": str(item.meta.webpage_url or ""),
                        "douyin_title": str(item.meta.title or "")[:200],
                        "source_kind": "douyin",
                        "channel_id": cid_clean,
                        "channel_name": cname_clean,
                        "channel_avatar": avatar_saved_path,
                        "watermark": cname_clean,
                        "watermark_pos": (watermark_pos or "top_center").strip(),
                        "tts_voice": (voice or "vi-VN-NamMinhNeural").strip(),
                        "tts_voice_style": (voice_style or "default").strip(),
                        "subtitle_preset": (subtitle_preset or "classic_white").strip(),
                        "gemini_model": (gemini_model or "gemini-3.6-flash").strip(),
                        "gemini_api_key": (gemini_api_key or "").strip(),
                    },
                    mix_artifacts=mix_arts,
                    account_token=acc.token,
                )
                jobs.append(job)

        if not jobs:
            msg = last_error_msg or "Không thể tải được video nào từ link đã cung cấp. Vui lòng kiểm tra lại link."
            raise HTTPException(
                status_code=400,
                detail=msg,
            )

        return {
            "acquired": len(jobs),
            "extracted_urls": raw_urls,
            "extracted_url": raw_urls[0] if raw_urls else "",
            "jobs": jobs,
            "primary_job_id": jobs[0]["job_id"] if jobs else None,
        }

    @app.post("/api/jobs")
    async def start_job(
        request: Request,
        video: UploadFile = File(...),
        audio_mode: str = Form("duck"),
        dub: str = Form(""),
        replace_audio: str = Form("false"),
        duck_original: str = Form("false"),
        model: str = Form(config.WHISPER_MODEL),
        device: str = Form(config.WHISPER_DEVICE),
        pause_for_review: str = Form("false"),
        quality_preset: str = Form(""),
        music_bed_volume: str = Form(""),
        dub_tts_volume: str = Form(""),
        duck_original_volume: str = Form(""),
        cover_old_subs: str = Form(""),
        cover_top: str = Form(""),
        cover_bottom: str = Form(""),
        channel_id: str = Form(""),
        channel_name: str = Form(""),
        channel_avatar: UploadFile = File(None),
        watermark_pos: str = Form("top_center"),
        voice: str = Form("vi-VN-NamMinhNeural"),
        voice_style: str = Form("default"),
        subtitle_preset: str = Form("classic_white"),
        gemini_model: str = Form("gemini-3.6-flash"),
        gemini_api_key: str = Form(""),
        account_token: str = Form(""),
        disclaimer_accepted: str = Form("true"),
    ):
        _require_web_pipeline()
        if (disclaimer_accepted or "").strip().lower() in {"0", "false", "no"}:
            raise HTTPException(
                status_code=400,
                detail="Bạn phải đồng ý với cam kết trách nhiệm nội dung trước khi thực hiện.",
            )

        tok = (account_token or "").strip() or request.headers.get("x-account-token") or ""
        acc = get_or_create_account(token=tok or None)
        if not acc.can_process():
            raise HTTPException(
                status_code=402,
                detail="Tài khoản đã hết phút miễn phí và phút đã nạp. Vui lòng nạp thêm để tiếp tục.",
            )

        dub_flag, replace_flag, duck_flag, keep_music_flag = _parse_audio_mode(
            audio_mode, dub, replace_audio, duck_original
        )
        if (replace_flag or duck_flag) and not dub_flag:
            raise HTTPException(
                status_code=400,
                detail="replace_audio/duck_original requires dub=true",
            )

        pause_flag = False
        mix_arts = _job_mix_artifacts(
            quality_preset=quality_preset,
            music_bed_volume=music_bed_volume,
            dub_tts_volume=dub_tts_volume,
            duck_original_volume=duck_original_volume,
            cover_old_subs=cover_old_subs,
            cover_top=cover_top,
            cover_bottom=cover_bottom,
        )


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

        if config.MAX_VIDEO_DURATION_S > 0:
            from core.ffmpeg_utils import get_media_duration

            try:
                dur = get_media_duration(upload_path)
                if dur > config.MAX_VIDEO_DURATION_S:
                    upload_path.unlink(missing_ok=True)
                    shutil.rmtree(paths.root, ignore_errors=True)
                    raise HTTPException(
                        status_code=400,
                        detail=(
                            f"Video dài {dur:.1f}s, vượt quá giới hạn cho phép "
                            f"{config.MAX_VIDEO_DURATION_S:.0f}s (tối đa {int(config.MAX_VIDEO_DURATION_S // 60)} phút). "
                            f"Vui lòng chọn video dưới 3 phút."
                        ),
                    )
            except HTTPException:
                raise
            except Exception as exc:
                logger.debug("Could not probe duration on upload: %s", exc)


        avatar_saved_path = ""
        if channel_avatar and channel_avatar.filename:
            try:
                av_bytes = await channel_avatar.read()
                if len(av_bytes) > 0:
                    av_dir = config.TEMP_DIR / "avatars"
                    av_dir.mkdir(parents=True, exist_ok=True)
                    av_ext = Path(channel_avatar.filename).suffix.lower() or ".png"
                    if av_ext not in {".png", ".jpg", ".jpeg", ".webp"}:
                        av_ext = ".png"
                    av_file = av_dir / f"av_{job_id}{av_ext}"
                    av_file.write_bytes(av_bytes)
                    avatar_saved_path = str(av_file)
            except Exception as exc:
                logger.warning("Could not save uploaded avatar: %s", exc)

        cid_clean = (channel_id or "").strip()
        cname_clean = (channel_name or "").strip()
        if cid_clean:
            from core.channel_feed import load_feed_config
            cfg = load_feed_config()
            ch = cfg.channel_by_id(cid_clean)
            if ch:
                if not cname_clean:
                    cname_clean = ch.label
                if not avatar_saved_path and ch.avatar_path and ch.avatar_path.is_file():
                    avatar_saved_path = str(ch.avatar_path)

        status = JobStatus(
            job_id=job_id,
            status="pending",
            stage="queued",
            progress=0.0,
            input=str(upload_path),
            dub=dub_flag,
            replace_audio=replace_flag,
            keep_music=keep_music_flag,
            duck_original=duck_flag,
            model=model,
            device=device,
            artifacts={
                "job_dir": str(paths.root),
                "upload": str(upload_path),
                "planned_output": str(paths.output),
                "account_token": str(acc.token or ""),
                "channel_id": cid_clean,
                "channel_name": cname_clean,
                "channel_avatar": avatar_saved_path,
                "watermark": cname_clean,
                "watermark_pos": (watermark_pos or "top_center").strip(),
                "tts_voice": (voice or "vi-VN-NamMinhNeural").strip(),
                "tts_voice_style": (voice_style or "default").strip(),
                "subtitle_preset": (subtitle_preset or "classic_white").strip(),
                "gemini_model": (gemini_model or "gemini-3.6-flash").strip(),
                "gemini_api_key": (gemini_api_key or "").strip(),
                **mix_arts,
            },
        )
        write_status(paths.status_path, status)

        pipeline_fn = run_pipeline

        def runner():
            with lock:
                running.add(job_id)
            _run_job(
                job_id=job_id,
                video_path=upload_path,
                dub=dub_flag,
                keep_music=keep_music_flag,
                replace_audio=replace_flag,
                duck_original=duck_flag,
                model=(model or config.WHISPER_MODEL).strip(),
                device=(device or config.WHISPER_DEVICE).strip(),
                output_path=paths.output,
                pause_for_review=pause_flag,
                pipeline_fn=pipeline_fn,
            )

        pos = web_queue.enqueue(job_id, runner, account_token=acc.token)
        urls = _job_urls(job_id)
        urls["success"] = True
        urls["queue_position"] = pos
        return urls

    @app.post("/api/jobs/start")
    async def start_job_alias(
        request: Request,
        video: UploadFile = File(None),
        url: str = Form(""),
        limit: str = Form(""),
        force: str = Form("false"),
        audio_mode: str = Form("duck"),
        dub: str = Form(""),
        replace_audio: str = Form("false"),
        duck_original: str = Form("false"),
        model: str = Form(config.WHISPER_MODEL),
        device: str = Form(config.WHISPER_DEVICE),
        pause_for_review: str = Form("false"),
        quality_preset: str = Form(""),
        music_bed_volume: str = Form(""),
        dub_tts_volume: str = Form(""),
        duck_original_volume: str = Form(""),
        cover_old_subs: str = Form(""),
        cover_top: str = Form(""),
        cover_bottom: str = Form(""),
        channel_id: str = Form(""),
        channel_name: str = Form(""),
        channel_avatar: UploadFile = File(None),
        watermark_pos: str = Form("top_center"),
        voice: str = Form("vi-VN-NamMinhNeural"),
        voice_style: str = Form("default"),
        subtitle_preset: str = Form("classic_white"),
        gemini_model: str = Form("gemini-3.6-flash"),
        gemini_api_key: str = Form(""),
        account_token: str = Form(""),
        disclaimer_accepted: str = Form("true"),
    ):
        if url and url.strip():
            res = await douyin_ingest(
                request=request,
                url=url,
                limit=limit,
                force=force,
                audio_mode=audio_mode,
                dub=dub,
                replace_audio=replace_audio,
                duck_original=duck_original,
                model=model,
                device=device,
                pause_for_review=pause_for_review,
                quality_preset=quality_preset,
                music_bed_volume=music_bed_volume,
                dub_tts_volume=dub_tts_volume,
                duck_original_volume=duck_original_volume,
                cover_old_subs=cover_old_subs,
                cover_top=cover_top,
                cover_bottom=cover_bottom,
                channel_id=channel_id,
                channel_name=channel_name,
                channel_avatar=channel_avatar,
                watermark_pos=watermark_pos,
                voice=voice,
                voice_style=voice_style,
                subtitle_preset=subtitle_preset,
                gemini_model=gemini_model,
                gemini_api_key=gemini_api_key,
                account_token=account_token,
                disclaimer_accepted=disclaimer_accepted,
            )
            return {
                "success": True,
                "job_id": res.get("primary_job_id"),
                "jobs": res.get("jobs", []),
                "acquired": res.get("acquired", 0),
            }
        if video:
            return await start_job(
                request=request,
                video=video,
                audio_mode=audio_mode,
                dub=dub,
                replace_audio=replace_audio,
                duck_original=duck_original,
                model=model,
                device=device,
                pause_for_review=pause_for_review,
                quality_preset=quality_preset,
                music_bed_volume=music_bed_volume,
                dub_tts_volume=dub_tts_volume,
                duck_original_volume=duck_original_volume,
                cover_old_subs=cover_old_subs,
                cover_top=cover_top,
                cover_bottom=cover_bottom,
                channel_id=channel_id,
                channel_name=channel_name,
                channel_avatar=channel_avatar,
                watermark_pos=watermark_pos,
                voice=voice,
                voice_style=voice_style,
                subtitle_preset=subtitle_preset,
                gemini_model=gemini_model,
                gemini_api_key=gemini_api_key,
                account_token=account_token,
                disclaimer_accepted=disclaimer_accepted,
            )
        raise HTTPException(status_code=400, detail="Vui lòng cung cấp link Douyin hoặc file video.")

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
        # An interrupted job can still be finishing in a stray FFmpeg process;
        # re-check so the user sees "xong" once the file becomes readable.
        if status.status == "error" and status.error == INTERRUPTED_ERROR:
            if _settle_interrupted_job(status_path, status):
                write_status(status_path, status)
        payload = status.to_dict()
        with lock:
            is_running = job_id in running
            payload["running"] = is_running
        payload.update(_job_live_fields(status, is_running))
        payload["output_ready"] = bool(
            status.output and Path(status.output).is_file() and status.status == "done"
        )
        payload["review_ready"] = status.status == "waiting_review"
        payload["queue_info"] = web_queue.get_queue_info(job_id)
        src = status.input
        if src and Path(src).is_file():
            payload["source_url"] = f"/api/jobs/{job_id}/source"
        return payload

    @app.get("/api/jobs/{job_id}/live")
    def get_job_live(job_id: str) -> dict:
        data = get_job(job_id)
        # Adapt data for frontend JobLiveFields
        step_display = data.get("stage")
        if data.get("live_state") == "review":
            step_display = "Chờ xem lại bản dịch"
        elif data.get("stage") == "whisper":
            step_display = "Nhận diện giọng nói (Whisper)"
        elif data.get("stage") == "translate":
            step_display = "Dịch thuật & Biên tập tiếng Việt"
        elif data.get("stage") == "tts":
            step_display = "Tạo giọng đọc lồng tiếng (Edge TTS)"
        elif data.get("stage") == "render":
            step_display = "Ghép video & Chèn phụ đề / Watermark"
        elif data.get("stage") == "publish":
            step_display = "Xuất bản ảnh bìa & băm đoạn Reels"

        artifacts = data.get("artifacts") or {}
        return {
            "job_id": job_id,
            "status": data.get("status"),
            "step": step_display,
            "error": data.get("error"),
            "output": data.get("output"),
            "source_duration": data.get("source_duration"),
            "queue_status": data.get("queue_info"),
            "artifacts": {
                "output": data.get("output"),
                "cover_png": artifacts.get("cover"),
                "reels_parts": artifacts.get("parts"),
            },
        }

    @app.get("/api/jobs/{job_id}/queue-status")
    def get_job_queue_status(job_id: str) -> dict:
        if Path(job_id).name != job_id or ".." in job_id:
            raise HTTPException(status_code=400, detail="Invalid job_id")
        return web_queue.get_queue_info(job_id)

    @app.get("/api/jobs/{job_id}/source")
    def get_source_video(job_id: str):
        if Path(job_id).name != job_id or ".." in job_id:
            raise HTTPException(status_code=400, detail="Invalid job_id")
        status_path = config.JOBS_DIR / job_id / "status.json"
        if not status_path.is_file():
            raise HTTPException(status_code=404, detail="Job not found")
        status = read_status(status_path)
        src = status.input
        if not src:
            raise HTTPException(status_code=404, detail="Source not recorded")
        path = Path(src)
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Source file missing")
        return FileResponse(
            path=path,
            media_type="video/mp4",
            content_disposition_type="inline",
        )

    @app.get("/api/jobs/{job_id}/transcript")
    def get_transcript(job_id: str) -> dict:
        if Path(job_id).name != job_id or ".." in job_id:
            raise HTTPException(status_code=400, detail="Invalid job_id")
        status_path = config.JOBS_DIR / job_id / "status.json"
        transcript_path = config.JOBS_DIR / job_id / "transcript.json"
        if not status_path.is_file():
            raise HTTPException(status_code=404, detail="Job not found")
        status = read_status(status_path)
        if not transcript_path.is_file():
            raise HTTPException(status_code=409, detail="Transcript not ready")
        try:
            segments = segments_from_json(transcript_path)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return {
            "job_id": job_id,
            "status": status.status,
            "stage": status.stage,
            "segments": [seg.to_dict() for seg in segments],
        }

    @app.post("/api/jobs/{job_id}/continue")
    def continue_job(job_id: str, body: dict | None = Body(default=None)):
        if Path(job_id).name != job_id or ".." in job_id:
            raise HTTPException(status_code=400, detail="Invalid job_id")
        status_path = config.JOBS_DIR / job_id / "status.json"
        if not status_path.is_file():
            raise HTTPException(status_code=404, detail="Job not found")
        status = read_status(status_path)
        if status.status != "waiting_review":
            raise HTTPException(
                status_code=409,
                detail=f"Job is not waiting for review (status={status.status})",
            )
        with lock:
            if job_id in running:
                raise HTTPException(status_code=409, detail="Job already running")

        segments = None
        if body and "segments" in body and body["segments"] is not None:
            raw = body["segments"]
            if not isinstance(raw, list):
                raise HTTPException(status_code=400, detail="segments must be a list")
            try:
                segments = [TranscriptSegment.from_dict(item) for item in raw]
            except Exception as exc:  # noqa: BLE001
                raise HTTPException(
                    status_code=400, detail=f"Invalid segments: {exc}"
                ) from exc

        account_token = (status.artifacts or {}).get("account_token")
        continue_fn = continue_pipeline

        def continue_runner():
            with lock:
                running.add(job_id)
            _continue_job(job_id, segments, continue_fn=continue_fn)

        pos = web_queue.enqueue(job_id, continue_runner, account_token=account_token)
        return {
            "job_id": job_id,
            "status": "pending",
            "stage": "queued",
            "queue_position": pos,
            "status_url": f"/api/jobs/{job_id}",
            "output_url": f"/api/jobs/{job_id}/output",
        }

    @app.get("/api/jobs/{job_id}/output")
    def get_output(job_id: str, download: str = ""):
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
        if _truthy(download):
            return FileResponse(
                path=out,
                media_type="video/mp4",
                filename=out.name,
                content_disposition_type="attachment",
            )
        # Inline stream for <video> preview (attachment breaks playback in browser).
        return FileResponse(
            path=out,
            media_type="video/mp4",
            content_disposition_type="inline",
        )

    @app.get("/api/jobs/{job_id}/stream")
    def stream_output(job_id: str):
        return get_output(job_id, download="")

    @app.get("/api/jobs/{job_id}/download")
    def download_output(job_id: str):
        return get_output(job_id, download="true")

    @app.get("/api/jobs/{job_id}/cover")
    def get_cover(job_id: str, download: str = ""):
        status = _read_job_status(job_id)
        assets = _publish_assets(status)
        if not assets["cover_ready"]:
            raise HTTPException(status_code=404, detail="Chưa có ảnh bìa")
        cover = Path(str(status.artifacts.get("cover")))
        return FileResponse(
            path=cover,
            media_type="image/jpeg",
            filename=f"{cover.parent.name}_bia.jpg",
            content_disposition_type="attachment" if _truthy(download) else "inline",
        )

    @app.get("/api/jobs/{job_id}/parts/{index}")
    def get_part(job_id: str, index: int):
        status = _read_job_status(job_id)
        part = _publish_part_path(status, index)
        if part is None:
            raise HTTPException(status_code=404, detail="Không có đoạn này")
        return FileResponse(
            path=part,
            media_type="video/mp4",
            filename=f"{part.parent.name}_{part.name}",
            content_disposition_type="attachment",
        )

    @app.get("/api/demo/video")
    def get_demo_video():
        demo_file = config.OUTPUT_DIR / "dy_7679664481349176616_vi.mp4"
        if not demo_file.is_file():
            candidates = sorted(config.OUTPUT_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
            if candidates:
                demo_file = candidates[0]
            else:
                raise HTTPException(status_code=404, detail="Demo video not found")
        return FileResponse(
            path=demo_file,
            media_type="video/mp4",
            content_disposition_type="inline",
        )

    @app.get("/api/demo/cover")
    def get_demo_cover():
        cover_file = config.OUTPUT_DIR / "reels" / "dy_7679664481349176616_vi" / "cover.jpg"
        if not cover_file.is_file():
            candidates = sorted(config.OUTPUT_DIR.glob("reels/**/cover.jpg"), key=lambda p: p.stat().st_mtime, reverse=True)
            if candidates:
                cover_file = candidates[0]
            else:
                raise HTTPException(status_code=404, detail="Demo cover not found")
        return FileResponse(
            path=cover_file,
            media_type="image/jpeg",
            content_disposition_type="inline",
        )

    @app.post("/api/settings/gemini-key")
    async def save_gemini_key(body: dict = Body(...)):
        from core.local_secrets import save_gemini_api_key

        key = str(body.get("api_key") or "").strip()
        try:
            path = save_gemini_api_key(key)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "configured": True, "path": str(path)}

    @app.get("/api/settings/gemini-key")
    def gemini_key_status():
        from core.local_secrets import gemini_configured

        return {"configured": gemini_configured()}

    from core.channel_feed import feed_status_dict

    @app.get("/api/feed")
    def get_feed():
        return feed_status_dict()

    @app.post("/api/feed/config")
    async def save_feed_config(body: dict = Body(...)):
        """
        Legacy endpoint kept for old browser tabs and scripts.

        It must not change the channel list at all: a stale tab posting its own
        textarea first wiped the user's real channels, then re-added a dead test
        channel. Adding is ``POST /api/channels``, removing is
        ``DELETE /api/channels/{id}``; here we only update known channels.
        """
        from core.channel_feed import FeedConfig, load_feed_config, save_feed_config

        data = body if isinstance(body, dict) else {}
        incoming = FeedConfig.from_dict(data)
        cfg = load_feed_config()

        for channel in incoming.channels:
            if cfg.channel_by_url(channel.url) is None:
                continue
            cfg.channels = [
                channel if c.url == channel.url else c for c in cfg.channels
            ]

        if data.get("catalog_limit") is not None:
            cfg.catalog_limit = incoming.catalog_limit
        if data.get("enabled") is not None:
            cfg.enabled = incoming.enabled

        path = save_feed_config(cfg)
        return {"ok": True, "path": str(path), "channels": len(cfg.channels)}

    def _channel_summary(entry: dict) -> dict:
        """Channel card payload: settings + queue counts + exported videos."""
        exported = [
            item
            for item in _library_items()
            if item.get("channel_id") == entry["id"]
        ]
        return {
            "id": entry["id"],
            "url": entry.get("url", ""),
            "urls": entry.get("urls") or ([entry["url"]] if entry.get("url") else []),
            "source_count": entry.get("source_count") or len(entry.get("urls") or ([entry["url"]] if entry.get("url") else [])),
            "label": entry.get("label", ""),
            "name": entry.get("name", ""),
            "handle": entry.get("handle", ""),
            "watermark": entry.get("watermark", ""),
            "watermark_pos": entry.get("watermark_pos", "top_center"),
            "avatar_url": entry.get("avatar_url"),
            "cover_top": entry.get("cover_top", 0.71),
            "cover_bottom": entry.get("cover_bottom", 0.84),
            "created_at": entry.get("created_at", ""),
            "voice": entry.get("voice", "vi-VN-NamMinhNeural"),
            "voice_style": entry.get("voice_style", "default"),
            "subtitle_preset": entry.get("subtitle_preset", "classic_white"),
            "gemini_api_key": entry.get("gemini_api_key", ""),
            "enabled": entry.get("enabled", True),
            "daily_limit": entry.get("daily_limit"),
            "audio_mode": entry.get("audio_mode"),
            "quality_preset": entry.get("quality_preset"),
            "gemini_polish": entry.get("gemini_polish"),
            "pause_for_review": entry.get("pause_for_review"),
            "catalog_count": entry.get("catalog_count", 0),
            "remaining": entry.get("remaining", 0),
            "last_error": entry.get("last_error", ""),
            "video_count": len(exported),
            "exported_count": sum(1 for x in exported if x.get("output")),
            "running_count": sum(1 for x in exported if x.get("live_state") == "running"),
        }

    @app.get("/api/channels")
    def list_channels():
        status = feed_status_dict()
        return {
            "channels": [_channel_summary(c) for c in status["channels"]],
            "max_channels": int(config.FEED_MAX_CHANNELS),
            "scheduler_enabled": status["config"].get("enabled", True),
            "gemini_configured": status["gemini_configured"],
            "busy": status["busy"],
        }

    @app.get("/api/channels/{channel_id}")
    def get_channel(channel_id: str):
        status = feed_status_dict()
        for entry in status["channels"]:
            if entry["id"] == channel_id:
                summary = _channel_summary(entry)
                summary["catalog"] = entry["catalog"]
                summary["videos"] = [
                    item
                    for item in _library_items()
                    if item.get("channel_id") == channel_id
                ]
                return summary
        raise HTTPException(status_code=404, detail="Không tìm thấy kênh.")

    @app.post("/api/channels")
    async def create_channel(body: dict = Body(...)):
        from core.channel_feed import add_channel

        try:
            data = body if isinstance(body, dict) else {}
            urls = data.get("urls")
            channel = add_channel(
                str(data.get("url") or ""),
                urls=urls if isinstance(urls, list) else None,
                **{k: v for k, v in data.items() if k not in {"url", "urls"}},
            )
        except DouyinSourceError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "id": channel.channel_id, "label": channel.label}

    @app.post("/api/channels/{channel_id}")
    async def edit_channel(channel_id: str, body: dict = Body(...)):
        from core.channel_feed import update_channel

        data = body if isinstance(body, dict) else {}
        try:
            channel = update_channel(channel_id, **data)
        except DouyinSourceError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"ok": True, "id": channel.channel_id, "label": channel.label}

    @app.delete("/api/channels/{channel_id}")
    def delete_channel(channel_id: str):
        from core.channel_feed import remove_channel

        ok, deleted = remove_channel(channel_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Không tìm thấy kênh.")
        return {"ok": True, "deleted": deleted}

    @app.post("/api/channels/{channel_id}/avatar")
    async def upload_channel_avatar(channel_id: str, avatar: UploadFile = File(...)):
        from core.channel_feed import load_feed_config, update_channel

        cfg = load_feed_config()
        channel = cfg.channel_by_id(channel_id)
        if channel is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy kênh.")

        if not avatar or not avatar.filename:
            raise HTTPException(status_code=400, detail="Vui lòng chọn file ảnh đại diện.")

        ext = Path(avatar.filename).suffix.lower()
        if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
            ext = ".png"

        av_dir = config.INPUT_DIR / "avatars"
        av_dir.mkdir(parents=True, exist_ok=True)
        # Save as canonical channel_id.ext
        av_file = av_dir / f"{channel_id}{ext}"
        content = await avatar.read()
        if len(content) == 0:
            raise HTTPException(status_code=400, detail="File ảnh rỗng.")
        av_file.write_bytes(content)

        update_channel(channel_id, avatar=av_file.name)
        return {
            "ok": True,
            "avatar": av_file.name,
            "avatar_url": f"/api/channels/{channel_id}/avatar?t={int(time.time())}",
        }

    @app.get("/api/channels/{channel_id}/avatar")
    def get_channel_avatar(channel_id: str):
        from core.channel_feed import load_feed_config

        cfg = load_feed_config()
        channel = cfg.channel_by_id(channel_id)
        if channel is None:
            raise HTTPException(status_code=404, detail="Không tìm thấy kênh.")

        path = channel.avatar_path
        if not path or not path.is_file():
            raise HTTPException(status_code=404, detail="Kênh chưa có ảnh đại diện.")

        media_type = "image/png"
        if path.suffix.lower() in {".jpg", ".jpeg"}:
            media_type = "image/jpeg"
        elif path.suffix.lower() == ".webp":
            media_type = "image/webp"

        return FileResponse(path, media_type=media_type)

    @app.post("/api/feed/refresh-catalog")
    def refresh_feed_catalog(channel_url: str = Form(""), channel_id: str = Form("")):
        _require_web_pipeline()
        from core.channel_feed import (
            load_feed_config,
            refresh_all_catalogs,
            refresh_catalog,
        )

        cfg = load_feed_config()
        if not cfg.channels:
            raise HTTPException(status_code=400, detail="Chưa cấu hình link kênh.")
        wanted = (channel_url or "").strip()
        if not wanted and channel_id.strip():
            found = cfg.channel_by_id(channel_id.strip())
            if found is None:
                raise HTTPException(status_code=404, detail="Không tìm thấy kênh.")
            wanted = found.url
        try:
            if wanted:
                refresh_catalog(cfg, wanted)
            else:
                refresh_all_catalogs(cfg)
        except DouyinSourceError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        status = feed_status_dict()
        return {
            "catalog_count": status["state"]["catalog_count"],
            "channels": [
                {
                    "id": c["id"],
                    "url": c["url"],
                    "urls": c.get("urls") or [c["url"]],
                    "catalog_count": c["catalog_count"],
                    "remaining": c["remaining"],
                    "last_error": c["last_error"],
                }
                for c in status["channels"]
            ],
        }

    @app.post("/api/feed/run")
    def run_feed(force: str = Form("false"), channel_id: str = Form("")):
        _require_web_pipeline()
        from core.channel_feed import run_channel_feed

        result = run_channel_feed(
            force=_truthy(force), only_channel_id=(channel_id or "").strip()
        )
        if result.get("status") == "busy":
            raise HTTPException(
                status_code=409,
                detail={
                    "message": result.get("message"),
                    "busy_channel": result.get("busy_channel") or "",
                },
            )
        return result

    @app.on_event("startup")
    def _bootstrap_douyin_cookies():
        """Materialize Douyin cookies from Render secrets before any ingest."""
        config.ensure_directories()
        try:
            from core.douyin_source.strategies.ytdlp import bootstrap_cookies_from_env

            path = bootstrap_cookies_from_env()
            if path is not None:
                logger.info("Douyin cookies ready: %s", path)
            else:
                logger.warning(
                    "Chưa có Douyin cookies — cloud ingest dễ thất bại. "
                    "Set DOUYIN_COOKIES_GZ_B64 (hoặc B64 / CONTENT) trên Render."
                )
        except Exception as exc:
            logger.warning("Không bootstrap được Douyin cookies: %s", exc)

    @app.on_event("startup")
    def _recover_orphan_jobs():
        """
        Settle jobs left mid-flight when the server was stopped.

        Their worker thread died with the old process, so nothing will ever
        update status.json again and the UI shows "treo" forever. FFmpeg often
        finished anyway, so a playable output file means the job is done.
        """
        config.ensure_directories()
        if not config.JOBS_DIR.is_dir():
            return

        for job_dir in config.JOBS_DIR.iterdir():
            status_path = job_dir / "status.json"
            if not job_dir.is_dir() or not status_path.is_file():
                continue
            try:
                status = read_status(status_path)
            except PipelineError:
                continue
            if status.status not in {"running", "pending"}:
                continue

            if _settle_interrupted_job(status_path, status):
                write_status(status_path, status)


    @app.get("/api/account/me")
    def get_my_account(request: Request, token: str = ""):
        tok = (token or "").strip() or request.headers.get("x-account-token") or ""
        acc = get_or_create_account(token=tok or None)
        return {
            "account_id": acc.account_id,
            "token": acc.token,
            "email": acc.email,
            "free_remaining": acc.free_remaining,
            "credits": acc.credits,
            "total_available": acc.total_available,
            "minutes_remaining": acc.total_available,
            "credit_unit": "minute",
            "gemini_api_key": getattr(acc, "gemini_api_key", "") or "",
            "can_process": acc.can_process(),
            "packages": list(CREDIT_PACKAGES.values()),
        }

    @app.post("/api/account/gemini-key")
    async def save_account_gemini_key(request: Request, body: dict = Body(...)):
        from core.account import update_account_gemini_key
        tok = request.headers.get("x-account-token") or str(body.get("token") or "")
        if not tok:
            raise HTTPException(status_code=401, detail="Thiếu mã token xác thực.")
        key = str(body.get("gemini_api_key") or "").strip()
        ok = update_account_gemini_key(tok, key)
        return {"ok": ok, "message": "Đã lưu Gemini API Key vào hồ sơ tài khoản."}

    @app.post("/api/gemini/validate")
    async def validate_gemini_key_endpoint(body: dict = Body(...)):
        from core.translator_gemini import validate_gemini_api_key
        api_key = str(body.get("api_key") or "").strip()
        model = str(body.get("model") or "").strip()
        if not api_key:
            raise HTTPException(status_code=400, detail="Vui lòng cung cấp api_key cần kiểm tra.")
        valid, msg = validate_gemini_api_key(api_key, model=model)
        return {"valid": valid, "message": msg}

    @app.post("/api/auth/register")
    async def auth_register(
        request: Request,
        email: str = Form(""),
        password: str = Form(""),
    ):
        req_email, req_pass = email, password
        if not req_email and not req_pass:
            try:
                body = await request.json()
                req_email = body.get("email", "")
                req_pass = body.get("password", "")
            except Exception:
                pass
        ok, acc, msg = register_account(req_email, req_pass)
        if not ok or not acc:
            raise HTTPException(status_code=400, detail=msg)
        return {
            "success": True,
            "message": msg,
            "token": acc.token,
            "email": acc.email,
            "free_remaining": acc.free_remaining,
            "credits": acc.credits,
            "total_available": acc.total_available,
            "gemini_api_key": getattr(acc, "gemini_api_key", "") or "",
            "account": {
                "account_id": acc.account_id,
                "email": acc.email,
                "free_remaining": acc.free_remaining,
                "credits": acc.credits,
                "total_available": acc.total_available,
                "gemini_api_key": getattr(acc, "gemini_api_key", "") or "",
            },
        }

    @app.post("/api/auth/login")
    async def auth_login(
        request: Request,
        email: str = Form(""),
        password: str = Form(""),
    ):
        req_email, req_pass = email, password
        if not req_email and not req_pass:
            try:
                body = await request.json()
                req_email = body.get("email", "")
                req_pass = body.get("password", "")
            except Exception:
                pass
        ok, acc, msg = authenticate_account(req_email, req_pass)
        if not ok or not acc:
            raise HTTPException(status_code=401, detail=msg)
        return {
            "success": True,
            "message": msg,
            "token": acc.token,
            "email": acc.email,
            "free_remaining": acc.free_remaining,
            "credits": acc.credits,
            "total_available": acc.total_available,
            "gemini_api_key": getattr(acc, "gemini_api_key", "") or "",
            "account": {
                "account_id": acc.account_id,
                "email": acc.email,
                "free_remaining": acc.free_remaining,
                "credits": acc.credits,
                "total_available": acc.total_available,
                "gemini_api_key": getattr(acc, "gemini_api_key", "") or "",
            },
        }

    @app.post("/api/auth/logout")
    def auth_logout():
        return {"success": True, "message": "Đã đăng xuất thành công."}

    @app.post("/api/auth/google")
    async def auth_google(request: Request, body: dict = Body(...)):
        from core.account import get_or_create_google_account
        access_token = str(body.get("access_token") or "").strip()
        if not access_token:
            raise HTTPException(status_code=400, detail="Thiếu access token xác thực.")

        supabase_url = config.SUPABASE_URL
        service_key = config.SUPABASE_SERVICE_ROLE_KEY
        if not (supabase_url and service_key):
            raise HTTPException(status_code=500, detail="Chưa cấu hình Supabase trên máy chủ.")

        import json
        import urllib.request
        user_url = f"{supabase_url.rstrip('/')}/auth/v1/user"
        req = urllib.request.Request(
            user_url,
            headers={
                "Authorization": f"Bearer {access_token}",
                "apikey": service_key,
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            logger.warning("Supabase Google Auth verification error: %s", exc)
            raise HTTPException(status_code=401, detail="Xác thực Google không thành công hoặc phiên đã hết hạn.") from exc

        email = data.get("email")
        if not email:
            raise HTTPException(status_code=400, detail="Không tìm thấy email từ tài khoản Google.")

        acc = get_or_create_google_account(email)
        return {
            "success": True,
            "message": "Đăng nhập Google thành công!",
            "token": acc.token,
            "email": acc.email,
            "free_remaining": acc.free_remaining,
            "credits": acc.credits,
            "total_available": acc.total_available,
            "gemini_api_key": getattr(acc, "gemini_api_key", "") or "",
            "account": {
                "account_id": acc.account_id,
                "email": acc.email,
                "free_remaining": acc.free_remaining,
                "credits": acc.credits,
                "total_available": acc.total_available,
                "gemini_api_key": getattr(acc, "gemini_api_key", "") or "",
            },
        }

    @app.post("/api/payment/create-order")
    def create_payment_order(
        request: Request,
        package_id: str = Form(...),
        account_token: str = Form(""),
        return_url: str = Form(""),
        cancel_url: str = Form(""),
    ):
        tok = (account_token or "").strip() or request.headers.get("x-account-token") or ""
        acc = get_or_create_account(token=tok or None)
        try:
            order = create_payment_link(
                account_id=acc.account_id,
                package_id=package_id,
                return_url=return_url,
                cancel_url=cancel_url,
            )
            return {
                "account_id": acc.account_id,
                "token": acc.token,
                **order,
            }
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=500, detail=f"Không tạo được đơn thanh toán: {exc}"
            ) from exc

    @app.post("/api/payment/webhook")
    async def payment_webhook(request: Request):
        try:
            payload = await request.json()
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid JSON payload") from exc
        ok, msg = handle_webhook_payment(payload)
        if not ok:
            return {"error": -1, "message": msg}
        return {"error": 0, "message": msg}

    @app.get("/api/payment/check/{order_id}")
    def check_payment_status(order_id: str, request: Request, token: str = ""):
        from core.payos import get_order_status
        tok = (token or "").strip() or request.headers.get("x-account-token") or ""
        acc = get_account_by_token(tok) if tok else None
        res = get_order_status(order_id)
        if not res.get("found"):
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng")
        return {
            "status": res.get("status", "PENDING"),
            "order_id": str(order_id),
            "credits": res.get("credits", 0),
            "free_remaining": acc.free_remaining if acc else 0,
            "paid_at": res.get("paid_at"),
        }

    @app.get("/api/payment/mock-checkout", response_class=HTMLResponse)
    def mock_checkout(order_code: int):
        ok, msg = handle_webhook_payment({"data": {"orderCode": order_code}})
        style = (
            "font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; "
            "max-width: 480px; margin: 60px auto; padding: 32px 24px; border-radius: 12px; "
            "border: 1px solid #e2e8f0; text-align: center; box-shadow: 0 4px 12px rgba(0,0,0,0.06);"
        )
        if ok:
            return HTMLResponse(
                f"<div style='{style} background: #f0fdf4;'><h2 style='color:#16a34a; margin-top:0;'>✓ Giả lập thanh toán thành công!</h2>"
                f"<p style='color:#334155; line-height:1.5;'>{msg}</p><p style='margin-top:24px;'><a href='/#/dich-le' "
                f"style='display:inline-block; padding:10px 24px; background:#16a34a; color:#fff; text-decoration:none; "
                f"border-radius:8px; font-weight:600;'>← Quay lại Douyin Tool</a></p></div>"
            )
        return HTMLResponse(
            f"<div style='{style} background: #fef2f2;'><h2 style='color:#dc2626; margin-top:0;'>✗ Thất bại</h2>"
            f"<p style='color:#334155;'>{msg}</p><p style='margin-top:24px;'><a href='/#/dich-le' "
            f"style='color:#dc2626; text-decoration:underline;'>Quay lại</a></p></div>",
            status_code=400,
        )

    @app.get("/api/app/check-license")
    def check_app_license(request: Request, token: str = ""):
        tok = (token or "").strip() or request.headers.get("x-account-token") or ""
        if not tok:
            raise HTTPException(status_code=401, detail="Thiếu token bản quyền")
        acc = get_account_by_token(tok)
        if not acc:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản với token này")
        return {
            "valid": True,
            "account_id": acc.account_id,
            "free_remaining": acc.free_remaining,
            "credits": acc.credits,
            "total_available": acc.total_available,
            "minutes_remaining": acc.total_available,
            "credit_unit": "minute",
            "can_process": acc.can_process(),
            "message": (
                "Bản quyền hợp lệ"
                if acc.can_process()
                else "Tài khoản đã hết phút miễn phí và phút đã nạp"
            ),
        }

    @app.post("/api/app/deduct-credit")
    def deduct_app_credit(
        request: Request,
        token: str = Form(""),
        job_id: str = Form(""),
        duration_s: str = Form(""),
        minutes: str = Form(""),
    ):
        from core.account import minutes_to_charge

        tok = (token or "").strip() or request.headers.get("x-account-token") or ""
        if not tok:
            raise HTTPException(status_code=401, detail="Thiếu mã token")
        if not (job_id or "").strip():
            raise HTTPException(status_code=400, detail="Thiếu job_id")

        mins_raw = (minutes or "").strip()
        dur_raw = (duration_s or "").strip()
        if mins_raw:
            try:
                charge = max(1, int(float(mins_raw)))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="minutes không hợp lệ") from exc
        elif dur_raw:
            try:
                charge = minutes_to_charge(float(dur_raw))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="duration_s không hợp lệ") from exc
        else:
            charge = 1

        ok, reason = consume_credit(tok, job_id, minutes=charge)
        if not ok:
            raise HTTPException(status_code=402, detail=reason)
        acc = get_account_by_token(tok)
        return {
            "success": True,
            "reason": reason,
            "minutes_charged": charge,
            "account_id": acc.account_id if acc else "",
            "total_available": acc.total_available if acc else 0,
            "minutes_remaining": acc.total_available if acc else 0,
        }

    @app.get("/api/app/package-info")
    def get_app_package_info():
        remote_url = os.getenv("WINDOWS_APP_DOWNLOAD_URL", "").strip()
        from scripts.package_windows_app import DIST_ZIP
        if DIST_ZIP.is_file():
            size_mb = DIST_ZIP.stat().st_size / (1024 * 1024)
            return {
                "available": True,
                "filename": DIST_ZIP.name,
                "size_mb": round(size_mb, 1),
                "url": "/api/app/download",
            }
        download_url = remote_url or "https://github.com/ndh-mi1/douyin-crawl/releases/latest/download/douyintrans-App-Windows.zip"
        return {
            "available": True,
            "filename": "douyintrans-App-Windows.zip",
            "size_mb": 205.7,
            "url": download_url,
        }

    @app.get("/api/app/download")
    @app.get("/api/app/download/")
    def download_app_package():
        from starlette.responses import RedirectResponse
        remote_url = os.getenv("WINDOWS_APP_DOWNLOAD_URL", "").strip()
        if remote_url:
            return RedirectResponse(url=remote_url, status_code=302)

        from scripts.package_windows_app import DIST_ZIP
        if DIST_ZIP.is_file():
            return FileResponse(
                str(DIST_ZIP),
                filename="douyintrans-App-Windows.zip",
                media_type="application/zip",
            )

        default_release = "https://github.com/ndh-mi1/douyin-crawl/releases/latest/download/douyintrans-App-Windows.zip"
        return RedirectResponse(url=default_release, status_code=302)

    @app.on_event("startup")
    def _web_queue_and_cleanup_startup():
        web_queue.start()
        try:
            cleanup_expired_jobs(max_age_hours=24.0)
        except Exception as exc:
            logger.warning("Initial cleanup of expired jobs error: %s", exc)

        def _cleanup_loop() -> None:
            while True:
                time.sleep(3600)
                try:
                    cleanup_expired_jobs(max_age_hours=24.0)
                except Exception as exc:
                    logger.warning("Periodic cleanup error: %s", exc)

        threading.Thread(target=_cleanup_loop, daemon=True, name="job-ttl-cleanup").start()

    return app


app = create_app()


def main(argv: list[str] | None = None) -> int:
    import argparse
    import os

    allow_remote = (
        os.getenv("ALLOW_REMOTE_HOSTS", "0").strip() in {"1", "true", "yes"}
        or bool(os.getenv("RENDER"))
        or bool(os.getenv("PORT"))
    )

    default_host = os.getenv("HOST", HOST)
    default_port = int(os.getenv("PORT", str(PORT)))

    parser = argparse.ArgumentParser(description="douyintrans Web UI")
    parser.add_argument("--host", default=default_host, help=f"Bind host (default {default_host})")
    parser.add_argument("--port", type=int, default=default_port, help=f"Port (default {default_port})")
    args = parser.parse_args(argv)

    if not allow_remote and args.host not in {"127.0.0.1", "localhost", "::1"}:
        print(
            "Refusing to bind non-local host. Use 127.0.0.1 only for local use, or set ALLOW_REMOTE_HOSTS=1 for Cloud.",
            flush=True,
        )
        return 2

    config.ensure_directories()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
    import uvicorn

    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
