"""Filesystem job dirs + status JSON orchestration (no DB)."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import config
from core.audio import extract_audio
from core.downloader import validate_video_input
from core.errors import AppError, PipelineError, SeparationError
from core.ffmpeg_utils import get_media_duration, get_video_dimensions, require_ffmpeg
from core.mixer import mix_dub_audio
from core.renderer import render_subtitle
from core.separator import separate_instrumental
from core.subtitle import generate_subtitles, resolve_subtitle_style_for_video
from core.transcriber import (
    TranscriptSegment,
    segments_from_json,
    segments_to_json,
    transcribe_audio,
)
from core.translator import translate_segments
from core.tts import build_dub_track

logger = logging.getLogger(__name__)

ProgressFn = Callable[[str], None]


def _artifact_float(status: JobStatus, key: str, default: float) -> float:
    raw = (status.artifacts or {}).get(key)
    if raw is None:
        return default
    try:
        return float(raw)
    except (TypeError, ValueError):
        return default


def _artifact_str(status: JobStatus, key: str, default: str) -> str:
    raw = (status.artifacts or {}).get(key)
    if raw is None:
        return default
    text = str(raw).strip()
    return text or default

# Rough UI progress (0–100) by stage.
_STAGE_PROGRESS: dict[str, float] = {
    "queued": 0.0,
    "validate": 5.0,
    "audio": 12.0,
    "transcribe": 28.0,
    "translate": 42.0,
    "gemini": 46.0,
    "review": 48.0,
    "tts": 62.0,
    "separate": 78.0,
    "subtitle": 88.0,
    "render": 95.0,
    "done": 100.0,
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def make_job_id(stem: str) -> str:
    """Build a filesystem-safe job id: ``YYYYMMDD_HHMMSS_<stem>``."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("_") or "job"
    return f"{ts}_{safe[:48]}"


@dataclass
class JobPaths:
    """Isolated working paths for one pipeline run."""

    job_id: str
    root: Path
    status_path: Path
    audio: Path
    transcript: Path
    ass: Path
    srt: Path
    dub: Path
    tts_clips: Path
    instrumental: Path
    mixed_audio: Path
    demucs_dir: Path
    output: Path


@dataclass
class PipelineResult:
    """Artifacts from a completed (or paused-at-review) pipeline run."""

    job_id: str
    video: Path
    audio: Path
    transcript: Path
    ass: Path
    srt: Path
    output: Path
    status_path: Path
    segments: list[TranscriptSegment]
    dub: Path | None = None
    mix_with_original: bool = False
    ffmpeg: str = ""
    model: str = ""
    device: str = ""
    waiting_review: bool = False


@dataclass
class JobStatus:
    job_id: str
    status: str = "pending"
    stage: str | None = None
    progress: float | None = None
    input: str | None = None
    output: str | None = None
    error: str | None = None
    dub: bool = False
    replace_audio: bool = False
    keep_music: bool = False
    duck_original: bool = False
    model: str | None = None
    device: str | None = None
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    artifacts: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "JobStatus":
        progress_raw = data.get("progress")
        progress: float | None
        try:
            progress = float(progress_raw) if progress_raw is not None else None
        except (TypeError, ValueError):
            progress = None
        return JobStatus(
            job_id=str(data["job_id"]),
            status=str(data.get("status", "pending")),
            stage=data.get("stage"),
            progress=progress,
            input=data.get("input"),
            output=data.get("output"),
            error=data.get("error"),
            dub=bool(data.get("dub", False)),
            replace_audio=bool(data.get("replace_audio", False)),
            keep_music=bool(data.get("keep_music", False)),
            duck_original=bool(data.get("duck_original", False)),
            model=data.get("model"),
            device=data.get("device"),
            created_at=str(data.get("created_at") or _utc_now()),
            updated_at=str(data.get("updated_at") or _utc_now()),
            artifacts=dict(data.get("artifacts") or {}),
        )


def job_root(job_id: str, *, jobs_dir: Path | None = None) -> Path:
    base = Path(jobs_dir) if jobs_dir else config.JOBS_DIR
    safe = Path(job_id).name
    if safe != job_id or ".." in job_id:
        raise PipelineError(f"Invalid job_id: {job_id!r}")
    return (base / safe).resolve()


def _paths_for_root(jid: str, root: Path, output: Path) -> JobPaths:
    return JobPaths(
        job_id=jid,
        root=root,
        status_path=root / "status.json",
        audio=root / "audio.wav",
        transcript=root / "transcript.json",
        ass=root / "subs.ass",
        srt=root / "subs.srt",
        dub=root / "dub.wav",
        tts_clips=root / "tts_clips",
        instrumental=root / "instrumental.wav",
        mixed_audio=root / "mixed_audio.wav",
        demucs_dir=root / "demucs",
        output=output,
    )


def create_job_paths(
    video_stem: str,
    *,
    job_id: str | None = None,
    output_path: str | Path | None = None,
    jobs_dir: Path | None = None,
) -> JobPaths:
    """Create an isolated job directory under ``temp/jobs/``."""
    config.ensure_directories()
    jid = job_id or make_job_id(video_stem)
    root = job_root(jid, jobs_dir=jobs_dir)
    if root.exists() and any(root.iterdir()):
        raise PipelineError(
            f"Job directory already exists and is not empty: {root}"
        )
    root.mkdir(parents=True, exist_ok=True)

    if output_path is None:
        out = config.OUTPUT_DIR / f"{video_stem}_vi.mp4"
    else:
        out = Path(output_path).expanduser()

    return _paths_for_root(jid, root, out)


def load_job_paths(
    job_id: str,
    *,
    jobs_dir: Path | None = None,
    output_path: str | Path | None = None,
) -> JobPaths:
    """Rebuild ``JobPaths`` for an existing job directory."""
    root = job_root(job_id, jobs_dir=jobs_dir)
    if not root.is_dir():
        raise PipelineError(f"Job directory not found: {root}")
    status_path = root / "status.json"
    planned: Path | None = None
    if status_path.is_file():
        status = read_status(status_path)
        raw = (status.artifacts or {}).get("planned_output") or status.output
        if raw:
            planned = Path(raw)
    if output_path is not None:
        out = Path(output_path).expanduser()
    elif planned is not None:
        out = planned
    else:
        out = config.OUTPUT_DIR / f"{job_id}_vi.mp4"
    return _paths_for_root(job_id, root, out)


def write_status(path: Path, status: JobStatus) -> Path:
    """Write status JSON (atomic-ish replace via temp file)."""
    status.updated_at = _utc_now()
    if status.progress is None and status.stage:
        status.progress = _STAGE_PROGRESS.get(str(status.stage))
    destination = Path(path).expanduser()
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(status.to_dict(), ensure_ascii=False, indent=2)
    tmp = destination.with_suffix(destination.suffix + ".tmp")
    tmp.write_text(payload, encoding="utf-8")
    try:
        tmp.replace(destination)
    except PermissionError:
        # Windows can briefly lock the destination during concurrent reads.
        destination.write_text(payload, encoding="utf-8")
        tmp.unlink(missing_ok=True)
    return destination.resolve()


def read_status(path: str | Path) -> JobStatus:
    source = Path(path).expanduser()
    if not source.is_file():
        raise PipelineError(f"Status JSON not found: {source}")
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PipelineError(f"Invalid status JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise PipelineError("Status JSON must be an object.")
    return JobStatus.from_dict(raw)


def _subtitle_style_kwargs(video_path: Path) -> dict[str, int | str]:
    try:
        width, height = get_video_dimensions(video_path)
        return resolve_subtitle_style_for_video(width, height)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Subtitle style probe failed (%s); using defaults.", exc)
        return {}


def _set_stage(
    paths: JobPaths,
    status: JobStatus,
    stage: str,
    *,
    progress: ProgressFn | None,
    label: str,
) -> None:
    status.status = "running"
    status.stage = stage
    status.progress = _STAGE_PROGRESS.get(stage, status.progress)
    write_status(paths.status_path, status)
    logger.info("Job %s stage=%s progress=%s", paths.job_id, stage, status.progress)
    if progress:
        progress(label)


def _resolve_dub_flags(
    *,
    dub: bool,
    keep_music: bool,
    replace_audio: bool,
    duck_original: bool,
) -> tuple[bool, bool, bool]:
    """Return exclusive (keep_music, replace_audio, duck_original) when dubbing."""
    if replace_audio and not dub:
        raise PipelineError("replace_audio requires dub=True.")
    if duck_original and not dub:
        raise PipelineError("duck_original requires dub=True.")
    if not dub:
        return False, False, False
    if replace_audio:
        return False, True, False
    if duck_original:
        return False, False, True
    return True, False, False


def _finish_from_transcript(
    *,
    paths: JobPaths,
    status: JobStatus,
    validated: Path,
    translated: list[TranscriptSegment],
    dub: bool,
    keep_music: bool,
    replace_audio: bool,
    duck_original: bool,
    whisper_model: str,
    whisper_device: str,
    ffmpeg_path: str,
    progress: ProgressFn | None,
) -> PipelineResult:
    """TTS (optional) → ASS → Demucs/mix → render after transcript is ready."""
    keep_music, replace_audio, duck_original = _resolve_dub_flags(
        dub=dub,
        keep_music=keep_music,
        replace_audio=replace_audio,
        duck_original=duck_original,
    )
    status.dub = dub
    status.replace_audio = replace_audio
    status.keep_music = keep_music
    status.duck_original = duck_original

    for path in (paths.ass, paths.srt):
        if path.exists():
            path.unlink()

    dub_track: Path | None = None
    mix = False
    final_audio: Path | None = None
    subtitle_segments = translated
    if dub:
        _set_stage(
            paths,
            status,
            "tts",
            progress=progress,
            label="Đang tạo giọng đọc tiếng Việt...",
        )
        if paths.dub.exists():
            paths.dub.unlink()
        try:
            media_dur = get_media_duration(validated)
        except Exception:  # noqa: BLE001
            media_dur = None
        dub_result = build_dub_track(
            translated,
            paths.dub,
            work_dir=paths.tts_clips,
            total_duration=media_dur,
            edge_rate=_artifact_str(status, "tts_edge_rate", config.TTS_EDGE_RATE),
        )
        dub_track = dub_result.path
        # Burn-in timings follow spoken VI audio (not original ZH slots).
        subtitle_segments = dub_result.timed_segments
        status.artifacts["dub"] = str(dub_track)

        if keep_music:
            _set_stage(
                paths,
                status,
                "separate",
                progress=progress,
                label="Đang tách nhạc nền (giữ nhạc, bỏ lời gốc)...",
            )
            try:
                if paths.instrumental.exists():
                    paths.instrumental.unlink()
                instrumental = separate_instrumental(
                    paths.audio,
                    paths.instrumental,
                    work_dir=paths.demucs_dir,
                )
                status.artifacts["instrumental"] = str(instrumental)
                if paths.mixed_audio.exists():
                    paths.mixed_audio.unlink()
                final_audio = mix_dub_audio(
                    instrumental,
                    dub_track,
                    paths.mixed_audio,
                    original_volume=_artifact_float(
                        status, "music_bed_volume", config.MUSIC_BED_VOLUME
                    ),
                    dub_volume=_artifact_float(
                        status, "dub_tts_volume", config.DUB_TTS_VOLUME
                    ),
                )
                status.artifacts["mixed_audio"] = str(final_audio)
                mix = False
            except SeparationError as exc:
                # Demucs/lameenc often blocked on locked-down Windows — keep going.
                logger.warning(
                    "Demucs keep-music failed; falling back to duck mix: %s",
                    exc,
                )
                status.artifacts["demucs_fallback"] = "duck"
                status.artifacts["demucs_error"] = str(exc.reason)[:300]
                _set_stage(
                    paths,
                    status,
                    "tts",
                    progress=progress,
                    label=(
                        "Demucs lỗi — tạm duck (nhỏ tiếng gốc) thay vì giữ nhạc sạch..."
                    ),
                )
                keep_music = False
                duck_original = True
                status.keep_music = False
                status.duck_original = True
                mix = True
                final_audio = dub_track
        elif duck_original:
            mix = True
            final_audio = dub_track
        else:
            # replace_audio
            mix = False
            final_audio = dub_track

    _set_stage(
        paths,
        status,
        "subtitle",
        progress=progress,
        label="Generating subtitles...",
    )
    ass_file, srt_file = generate_subtitles(
        subtitle_segments,
        paths.ass,
        paths.srt,
        **_subtitle_style_kwargs(validated),
    )
    status.artifacts["ass"] = str(ass_file)
    status.artifacts["srt"] = str(srt_file)

    _set_stage(
        paths,
        status,
        "render",
        progress=progress,
        label="Rendering final video...",
    )
    if paths.output.exists():
        if paths.output.is_dir():
            raise PipelineError(
                f"output_path must be a file path, not a directory: {paths.output}"
            )
        paths.output.unlink()
    rendered = render_subtitle(
        validated,
        ass_file,
        paths.output,
        audio_path=final_audio if dub else None,
        mix_with_original=mix,
        original_volume=_artifact_float(
            status, "duck_original_volume", config.DUB_ORIGINAL_VOLUME
        ),
        dub_volume=_artifact_float(status, "dub_tts_volume", config.DUB_TTS_VOLUME),
    )
    status.artifacts["output"] = str(rendered)

    status.status = "done"
    status.stage = "done"
    status.progress = 100.0
    status.output = str(rendered)
    status.error = None
    write_status(paths.status_path, status)

    return PipelineResult(
        job_id=paths.job_id,
        video=validated,
        audio=paths.audio,
        transcript=paths.transcript,
        ass=ass_file,
        srt=srt_file,
        output=rendered,
        status_path=paths.status_path.resolve(),
        segments=translated,
        dub=dub_track,
        mix_with_original=mix,
        ffmpeg=ffmpeg_path,
        model=whisper_model,
        device=whisper_device,
        waiting_review=False,
    )


def run_pipeline(
    video_path: str | Path,
    *,
    dub: bool = False,
    keep_music: bool = True,
    replace_audio: bool = False,
    duck_original: bool = False,
    model: str | None = None,
    device: str | None = None,
    output_path: str | Path | None = None,
    job_id: str | None = None,
    jobs_dir: Path | None = None,
    progress: ProgressFn | None = None,
    pause_for_review: bool = False,
    gemini_polish: bool | None = None,
) -> PipelineResult:
    """
    Run the local pipeline into an isolated job dir + status.json.

    When ``pause_for_review=True``, stop after translation with
    ``status=waiting_review`` so the UI can edit Vietnamese cues, then call
    ``continue_pipeline``.

    Dub modes (when ``dub=True``):
    - ``keep_music=True`` (default): Demucs removes original vocals, keeps
      music/SFX bed, mixes Vietnamese TTS on top.
    - ``replace_audio=True``: final audio is TTS-only.
    - ``duck_original=True``: mix quiet full original under TTS (no separation).
    """
    keep_music, replace_audio, duck_original = _resolve_dub_flags(
        dub=dub,
        keep_music=keep_music,
        replace_audio=replace_audio,
        duck_original=duck_original,
    )

    whisper_model = model or config.WHISPER_MODEL
    whisper_device = device or config.WHISPER_DEVICE

    validated = validate_video_input(video_path, check_ffmpeg=True)
    ffmpeg_path = require_ffmpeg()
    # Web UI may pre-create the job dir (upload + status.json) before starting.
    if job_id:
        existing = job_root(job_id, jobs_dir=jobs_dir)
        if existing.is_dir() and any(existing.iterdir()):
            paths = load_job_paths(
                job_id, jobs_dir=jobs_dir, output_path=output_path
            )
        else:
            paths = create_job_paths(
                validated.stem,
                job_id=job_id,
                output_path=output_path,
                jobs_dir=jobs_dir,
            )
    else:
        paths = create_job_paths(
            validated.stem,
            job_id=job_id,
            output_path=output_path,
            jobs_dir=jobs_dir,
        )

    status = JobStatus(
        job_id=paths.job_id,
        status="running",
        stage="validate",
        progress=_STAGE_PROGRESS["validate"],
        input=str(validated),
        dub=dub,
        replace_audio=replace_audio,
        keep_music=keep_music,
        duck_original=duck_original,
        model=whisper_model,
        device=whisper_device,
        artifacts={
            "job_dir": str(paths.root),
            "planned_output": str(paths.output),
            "keep_music": str(bool(dub and keep_music)),
            "duck_original": str(bool(dub and duck_original)),
            "pause_for_review": str(bool(pause_for_review)),
        },
    )
    write_status(paths.status_path, status)
    if progress:
        progress("Validating input...")

    try:
        _set_stage(paths, status, "audio", progress=progress, label="Extracting audio...")
        if paths.audio.exists():
            paths.audio.unlink()
        audio_path = extract_audio(validated, paths.audio)
        status.artifacts["audio"] = str(audio_path)

        _set_stage(
            paths,
            status,
            "transcribe",
            progress=progress,
            label="Transcribing Chinese speech...",
        )
        if paths.transcript.exists():
            paths.transcript.unlink()
        segments = transcribe_audio(
            audio_path,
            language=config.SOURCE_LANGUAGE,
            model_size=whisper_model,
            device=whisper_device,
        )

        _set_stage(
            paths,
            status,
            "translate",
            progress=progress,
            label="Translating to Vietnamese...",
        )
        translated = translate_segments(segments)
        transcript_path = segments_to_json(translated, paths.transcript)
        status.artifacts["transcript"] = str(transcript_path)
        status.artifacts["segments"] = str(len(translated))

        use_gemini = gemini_polish if gemini_polish is not None else config.GEMINI_POLISH_ENABLED
        if use_gemini and (config.GEMINI_API_KEY or "").strip():
            from core.translator_gemini import polish_segments_gemini

            _set_stage(
                paths,
                status,
                "gemini",
                progress=progress,
                label="Gemini đang sửa bản dịch...",
            )
            translated = polish_segments_gemini(translated)
            transcript_path = segments_to_json(translated, paths.transcript)
            status.artifacts["transcript"] = str(transcript_path)
            status.artifacts["gemini_polished"] = "true"

        if pause_for_review:
            status.status = "waiting_review"
            status.stage = "review"
            status.progress = _STAGE_PROGRESS["review"]
            status.error = None
            write_status(paths.status_path, status)
            if progress:
                progress("Waiting for translation review...")
            logger.info("Job %s paused for translation review", paths.job_id)
            return PipelineResult(
                job_id=paths.job_id,
                video=validated,
                audio=audio_path,
                transcript=transcript_path,
                ass=paths.ass,
                srt=paths.srt,
                output=paths.output,
                status_path=paths.status_path.resolve(),
                segments=translated,
                ffmpeg=ffmpeg_path,
                model=whisper_model,
                device=whisper_device,
                waiting_review=True,
            )

        return _finish_from_transcript(
            paths=paths,
            status=status,
            validated=validated,
            translated=translated,
            dub=dub,
            keep_music=keep_music,
            replace_audio=replace_audio,
            duck_original=duck_original,
            whisper_model=whisper_model,
            whisper_device=whisper_device,
            ffmpeg_path=ffmpeg_path,
            progress=progress,
        )
    except AppError as exc:
        status.status = "error"
        status.error = str(exc)
        status.stage = status.stage or exc.stage
        write_status(paths.status_path, status)
        raise
    except Exception as exc:  # noqa: BLE001
        status.status = "error"
        status.error = f"Unexpected failure: {exc}"
        write_status(paths.status_path, status)
        raise PipelineError(f"Unexpected pipeline failure: {exc}") from exc


def continue_pipeline(
    job_id: str,
    *,
    segments: list[TranscriptSegment] | None = None,
    jobs_dir: Path | None = None,
    progress: ProgressFn | None = None,
) -> PipelineResult:
    """
    Resume a job paused at ``waiting_review``.

    If ``segments`` is provided, overwrite ``transcript.json`` with the edited
    Vietnamese translations before TTS/render.
    """
    paths = load_job_paths(job_id, jobs_dir=jobs_dir)
    status = read_status(paths.status_path)
    if status.status != "waiting_review":
        raise PipelineError(
            f"Job {job_id!r} is not waiting for review "
            f"(status={status.status!r}, stage={status.stage!r})."
        )
    if not status.input:
        raise PipelineError(f"Job {job_id!r} has no input path in status.json")

    validated = Path(status.input).expanduser()
    if not validated.is_file():
        raise PipelineError(f"Input video missing for job {job_id!r}: {validated}")
    ffmpeg_path = require_ffmpeg()

    try:
        if segments is not None:
            if paths.transcript.exists():
                paths.transcript.unlink()
            transcript_path = segments_to_json(segments, paths.transcript)
            translated = segments
        else:
            if not paths.transcript.is_file():
                raise PipelineError(
                    f"Transcript missing for job {job_id!r}: {paths.transcript}"
                )
            translated = segments_from_json(paths.transcript)
            transcript_path = paths.transcript.resolve()

        status.artifacts["transcript"] = str(transcript_path)
        status.artifacts["segments"] = str(len(translated))
        status.error = None
        status.status = "running"
        write_status(paths.status_path, status)

        return _finish_from_transcript(
            paths=paths,
            status=status,
            validated=validated,
            translated=translated,
            dub=bool(status.dub),
            keep_music=bool(status.keep_music),
            replace_audio=bool(status.replace_audio),
            duck_original=bool(status.duck_original),
            whisper_model=status.model or config.WHISPER_MODEL,
            whisper_device=status.device or config.WHISPER_DEVICE,
            ffmpeg_path=ffmpeg_path,
            progress=progress,
        )
    except AppError as exc:
        status.status = "error"
        status.error = str(exc)
        status.stage = status.stage or exc.stage
        write_status(paths.status_path, status)
        raise
    except Exception as exc:  # noqa: BLE001
        status.status = "error"
        status.error = f"Unexpected failure: {exc}"
        write_status(paths.status_path, status)
        raise PipelineError(f"Unexpected pipeline failure: {exc}") from exc
