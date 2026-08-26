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
from core.errors import AppError, PipelineError
from core.ffmpeg_utils import get_media_duration, require_ffmpeg
from core.mixer import mix_dub_audio
from core.renderer import render_subtitle
from core.separator import separate_instrumental
from core.subtitle import generate_subtitles
from core.transcriber import TranscriptSegment, segments_to_json, transcribe_audio
from core.translator import translate_segments
from core.tts import build_dub_track

logger = logging.getLogger(__name__)

ProgressFn = Callable[[str], None]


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
    """Artifacts from a completed pipeline run."""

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


@dataclass
class JobStatus:
    job_id: str
    status: str = "pending"
    stage: str | None = None
    input: str | None = None
    output: str | None = None
    error: str | None = None
    dub: bool = False
    replace_audio: bool = False
    model: str | None = None
    device: str | None = None
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    artifacts: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "JobStatus":
        return JobStatus(
            job_id=str(data["job_id"]),
            status=str(data.get("status", "pending")),
            stage=data.get("stage"),
            input=data.get("input"),
            output=data.get("output"),
            error=data.get("error"),
            dub=bool(data.get("dub", False)),
            replace_audio=bool(data.get("replace_audio", False)),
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
        output=out,
    )


def write_status(path: Path, status: JobStatus) -> Path:
    """Write status JSON (atomic-ish replace via temp file)."""
    status.updated_at = _utc_now()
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
    write_status(paths.status_path, status)
    logger.info("Job %s stage=%s", paths.job_id, stage)
    if progress:
        progress(label)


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
) -> PipelineResult:
    """
    Run the full local pipeline into an isolated job dir + status.json.

    Dub modes (when ``dub=True``):
    - ``keep_music=True`` (default): Demucs removes original vocals, keeps
      music/SFX bed, mixes Vietnamese TTS on top.
    - ``replace_audio=True``: final audio is TTS-only.
    - ``duck_original=True``: mix quiet full original under TTS (no separation).
    """
    if (replace_audio or duck_original or keep_music) and not dub:
        # keep_music alone without dub is ignored; only validate replace/duck.
        pass
    if replace_audio and not dub:
        raise PipelineError("replace_audio requires dub=True.")
    if duck_original and not dub:
        raise PipelineError("duck_original requires dub=True.")

    # Resolve exclusive dub audio policy.
    if dub:
        if replace_audio:
            keep_music = False
            duck_original = False
        elif duck_original:
            keep_music = False
        else:
            keep_music = True

    whisper_model = model or config.WHISPER_MODEL
    whisper_device = device or config.WHISPER_DEVICE

    validated = validate_video_input(video_path, check_ffmpeg=True)
    ffmpeg_path = require_ffmpeg()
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
        input=str(validated),
        dub=dub,
        replace_audio=replace_audio,
        model=whisper_model,
        device=whisper_device,
        artifacts={
            "job_dir": str(paths.root),
            "keep_music": str(bool(dub and keep_music)),
            "duck_original": str(bool(dub and duck_original)),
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

        _set_stage(
            paths,
            status,
            "subtitle",
            progress=progress,
            label="Generating subtitles...",
        )
        for path in (paths.ass, paths.srt):
            if path.exists():
                path.unlink()
        ass_file, srt_file = generate_subtitles(translated, paths.ass, paths.srt)
        status.artifacts["ass"] = str(ass_file)
        status.artifacts["srt"] = str(srt_file)

        dub_track: Path | None = None
        mix = False
        final_audio: Path | None = None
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
            dub_track = build_dub_track(
                translated,
                paths.dub,
                work_dir=paths.tts_clips,
                total_duration=media_dur,
            )
            status.artifacts["dub"] = str(dub_track)

            if keep_music:
                _set_stage(
                    paths,
                    status,
                    "separate",
                    progress=progress,
                    label="Đang tách nhạc nền (giữ nhạc, bỏ lời gốc)...",
                )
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
                    original_volume=config.MUSIC_BED_VOLUME,
                    dub_volume=config.DUB_TTS_VOLUME,
                )
                status.artifacts["mixed_audio"] = str(final_audio)
                mix = False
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
        )
        status.artifacts["output"] = str(rendered)

        status.status = "done"
        status.stage = "done"
        status.output = str(rendered)
        status.error = None
        write_status(paths.status_path, status)

        return PipelineResult(
            job_id=paths.job_id,
            video=validated,
            audio=audio_path,
            transcript=transcript_path,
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
