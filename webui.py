"""Local web UI (Phase 10) — FastAPI on 127.0.0.1 only."""

import logging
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

logger = logging.getLogger(__name__)

_INDEX_PATH = Path(__file__).resolve().parent / "webui_static" / "index.html"


def _load_index_html() -> str:
    if not _INDEX_PATH.is_file():
        raise FileNotFoundError(f"UI template missing: {_INDEX_PATH}")
    return _INDEX_PATH.read_text(encoding="utf-8")


HOST = "127.0.0.1"
PORT = 8765
MAX_UPLOAD_BYTES = 500 * 1024 * 1024  # 500 MiB soft limit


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
    from fastapi import Body, FastAPI, File, Form, HTTPException, UploadFile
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
        pause_for_review,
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
                pause_for_review=pause_for_review,
            )
        except AppError as exc:
            logger.error("Job %s failed: %s", job_id, exc)
        except Exception:  # noqa: BLE001
            logger.exception("Job %s crashed", job_id)
        finally:
            with lock:
                running.discard(job_id)

    def _continue_job(job_id, segments):
        try:
            continue_pipeline(job_id, segments=segments)
        except AppError as exc:
            logger.error("Job %s continue failed: %s", job_id, exc)
        except Exception:  # noqa: BLE001
            logger.exception("Job %s continue crashed", job_id)
        finally:
            with lock:
                running.discard(job_id)

    @app.get("/", response_class=HTMLResponse)
    def index():
        return _load_index_html()

    @app.get("/favicon.ico")
    def favicon():
        icon = config.PROJECT_ROOT / "assets" / "app.ico"
        if not icon.is_file():
            raise HTTPException(status_code=404, detail="Icon missing")
        return FileResponse(path=icon, media_type="image/x-icon")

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
    ) -> dict:
        """Copy a local video into a new job dir and start the pipeline thread."""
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
                "pause_for_review": pause_flag,
            },
            daemon=True,
            name=f"job-{job_id}",
        )
        thread.start()
        return _job_urls(job_id)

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
                    "channel_id": arts.get("feed_channel_id"),
                    "channel_name": arts.get("feed_channel_name"),
                    "created_at": status.created_at,
                }
            )
        return items

    @app.get("/api/library")
    def list_library(channel_id: str = ""):
        """
        Jobs for one channel, or the ones belonging to no channel.

        ``channel_id=none`` is what the single-link page asks for: videos made
        from a pasted link should not show up mixed with a channel's output.
        """
        items = _library_items()
        wanted = (channel_id or "").strip()
        if wanted == "none":
            items = [x for x in items if not x.get("channel_id")]
        elif wanted:
            items = [x for x in items if x.get("channel_id") == wanted]
        return {"items": items}

    @app.post("/api/douyin/ingest")
    async def douyin_ingest(
        url: str = Form(...),
        limit: str = Form(""),
        force: str = Form("false"),
        audio_mode: str = Form("duck"),
        dub: str = Form(""),
        replace_audio: str = Form("false"),
        duck_original: str = Form("false"),
        model: str = Form(config.WHISPER_MODEL),
        device: str = Form(config.WHISPER_DEVICE),
        pause_for_review: str = Form("true"),
        quality_preset: str = Form(""),
        music_bed_volume: str = Form(""),
        dub_tts_volume: str = Form(""),
        duck_original_volume: str = Form(""),
    ):
        from core.douyin_source import extract_douyin_url, ingest_douyin_url

        paste = (url or "").strip()
        if not paste:
            raise HTTPException(status_code=400, detail="Missing Douyin URL")
        raw_url = extract_douyin_url(paste)
        if not raw_url:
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
        pause_flag = _truthy(pause_for_review)
        force_flag = _truthy(force)
        mix_arts = _job_mix_artifacts(
            quality_preset=quality_preset,
            music_bed_volume=music_bed_volume,
            dub_tts_volume=dub_tts_volume,
            duck_original_volume=duck_original_volume,
        )

        try:
            acquired = ingest_douyin_url(
                raw_url,
                limit=lim,
                force=force_flag,
            )
        except DouyinSourceError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except AppError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        jobs: list[dict] = []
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
                },
                mix_artifacts=mix_arts,
            )
            jobs.append(job)

        return {
            "acquired": len(jobs),
            "extracted_url": raw_url,
            "jobs": jobs,
            "primary_job_id": jobs[0]["job_id"] if jobs else None,
        }

    @app.post("/api/jobs")
    async def start_job(
        video: UploadFile = File(...),
        audio_mode: str = Form("duck"),
        dub: str = Form(""),
        replace_audio: str = Form("false"),
        duck_original: str = Form("false"),
        model: str = Form(config.WHISPER_MODEL),
        device: str = Form(config.WHISPER_DEVICE),
        pause_for_review: str = Form("true"),
        quality_preset: str = Form(""),
        music_bed_volume: str = Form(""),
        dub_tts_volume: str = Form(""),
        duck_original_volume: str = Form(""),
    ):
        dub_flag, replace_flag, duck_flag, keep_music_flag = _parse_audio_mode(
            audio_mode, dub, replace_audio, duck_original
        )
        if (replace_flag or duck_flag) and not dub_flag:
            raise HTTPException(
                status_code=400,
                detail="replace_audio/duck_original requires dub=true",
            )

        pause_flag = _truthy(pause_for_review)
        mix_arts = _job_mix_artifacts(
            quality_preset=quality_preset,
            music_bed_volume=music_bed_volume,
            dub_tts_volume=dub_tts_volume,
            duck_original_volume=duck_original_volume,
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
                **mix_arts,
            },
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
                "pause_for_review": pause_flag,
            },
            daemon=True,
            name=f"job-{job_id}",
        )
        thread.start()
        return _job_urls(job_id)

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
        src = status.input
        if src and Path(src).is_file():
            payload["source_url"] = f"/api/jobs/{job_id}/source"
        return payload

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
            running.add(job_id)

        segments = None
        if body and "segments" in body and body["segments"] is not None:
            raw = body["segments"]
            if not isinstance(raw, list):
                with lock:
                    running.discard(job_id)
                raise HTTPException(status_code=400, detail="segments must be a list")
            try:
                segments = [TranscriptSegment.from_dict(item) for item in raw]
            except Exception as exc:  # noqa: BLE001
                with lock:
                    running.discard(job_id)
                raise HTTPException(
                    status_code=400, detail=f"Invalid segments: {exc}"
                ) from exc

        thread = threading.Thread(
            target=_continue_job,
            kwargs={"job_id": job_id, "segments": segments},
            daemon=True,
            name=f"continue-{job_id}",
        )
        thread.start()
        return {
            "job_id": job_id,
            "status": "running",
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
            "url": entry["url"],
            "label": entry["label"],
            "name": entry.get("name", ""),
            "enabled": entry.get("enabled", True),
            "daily_limit": entry.get("daily_limit"),
            "audio_mode": entry.get("audio_mode"),
            "quality_preset": entry.get("quality_preset"),
            "gemini_polish": entry.get("gemini_polish"),
            "pause_for_review": entry.get("pause_for_review"),
            "catalog_count": entry["catalog_count"],
            "remaining": entry["remaining"],
            "last_error": entry["last_error"],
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

        data = body if isinstance(body, dict) else {}
        try:
            channel = add_channel(
                str(data.get("url") or ""),
                **{k: v for k, v in data.items() if k != "url"},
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

        if not remove_channel(channel_id):
            raise HTTPException(status_code=404, detail="Không tìm thấy kênh.")
        return {"ok": True}

    @app.post("/api/feed/refresh-catalog")
    def refresh_feed_catalog(channel_url: str = Form(""), channel_id: str = Form("")):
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
                    "url": c["url"],
                    "catalog_count": c["catalog_count"],
                    "remaining": c["remaining"],
                    "last_error": c["last_error"],
                }
                for c in status["channels"]
            ],
        }

    @app.post("/api/feed/run")
    def run_feed(force: str = Form("false"), channel_id: str = Form("")):
        from core.channel_feed import run_channel_feed

        result = run_channel_feed(
            force=_truthy(force), only_channel_id=(channel_id or "").strip()
        )
        if result.get("status") == "busy":
            raise HTTPException(status_code=409, detail=result.get("message"))
        return result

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

    @app.on_event("startup")
    def _feed_scheduler_startup():
        if not config.FEED_SCHEDULER_ENABLED:
            return

        def _loop() -> None:
            import time
            from core.channel_feed import run_channel_feed_if_needed

            while True:
                try:
                    run_channel_feed_if_needed()
                except Exception:  # noqa: BLE001
                    logger.exception("Feed scheduler tick failed")
                time.sleep(max(300, int(config.FEED_CHECK_INTERVAL_S)))

        threading.Thread(target=_loop, daemon=True, name="feed-scheduler").start()

    return app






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
