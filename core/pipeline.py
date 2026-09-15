"""Filesystem job dirs + status JSON orchestration (no DB)."""

from __future__ import annotations

import json
import logging
import re
import shutil
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import config
from core.audio import extract_audio
from core.downloader import validate_video_input
from core.errors import AppError, PipelineError, SeparationError, TranslationError
from core.ffmpeg_utils import get_media_duration, get_video_dimensions, require_ffmpeg
from core.mixer import mix_dub_audio
from core.renderer import render_subtitle
from core.separator import separate_instrumental
from core.subtitle import generate_subtitles, resolve_subtitle_style_for_video
from core.transcriber import (
    TranscriptSegment,
    clamp_asr_segment_timestamps,
    drop_hallucinated_segments,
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


def _artifact_optional_float(status: JobStatus, key: str) -> float | None:
    raw = (status.artifacts or {}).get(key)
    if raw is None or raw == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None



def _artifact_str(status: JobStatus, key: str, default: str) -> str:
    raw = (status.artifacts or {}).get(key)
    if raw is None:
        return default
    text = str(raw).strip()
    return text or default


def _artifact_bool(status: JobStatus, key: str, default: bool = False) -> bool:
    raw = (status.artifacts or {}).get(key)
    if raw is None:
        return default
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def _artifact_whisper_options(status: JobStatus) -> dict[str, Any]:
    beam_raw = (status.artifacts or {}).get("whisper_beam")
    vad_raw = (status.artifacts or {}).get("whisper_vad")
    opts: dict[str, Any] = {}
    if beam_raw is not None:
        try:
            opts["beam_size"] = max(1, int(str(beam_raw).strip()))
        except ValueError:
            pass
    if vad_raw is not None:
        opts["vad_filter"] = str(vad_raw).strip().lower() in {"1", "true", "yes", "on"}
    return opts


def _music_source_audio(paths: JobPaths, video: Path) -> Path:
    """
    Full-bandwidth audio for Demucs.

    ``paths.audio`` is mono 16 kHz for ASR; separating that leaves the music bed
    with nothing above 8 kHz, which sounds muffled and buzzy under the dub.
    """
    if paths.audio_hq.is_file() and paths.audio_hq.stat().st_size > 0:
        return paths.audio_hq
    try:
        return extract_audio(
            video,
            paths.audio_hq,
            sample_rate=config.MUSIC_SEPARATION_SAMPLE_RATE,
            channels=config.MUSIC_SEPARATION_CHANNELS,
        )
    except AppError as exc:
        logger.warning(
            "Could not extract full-bandwidth audio (%s); "
            "falling back to the 16 kHz ASR track for separation.",
            exc,
        )
        return paths.audio


def _load_transcript_segments(paths: JobPaths) -> list[TranscriptSegment] | None:
    if not paths.transcript.is_file():
        return None
    try:
        segments = segments_from_json(paths.transcript)
    except Exception:  # noqa: BLE001
        return None
    return segments if segments else None


def _segments_have_translation(segments: list[TranscriptSegment]) -> bool:
    return any((seg.translation or "").strip() for seg in segments)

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
    "publish": 98.0,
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
    audio_hq: Path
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
    # None for music-only clips: no subtitles are produced for them.
    ass: Path | None
    srt: Path | None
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
        audio_hq=root / "audio_hq.wav",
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
    # Windows can lock file momentarily during atomic write / replace
    last_err: Exception | None = None
    for attempt in range(5):
        try:
            raw = json.loads(source.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise PipelineError("Status JSON must be an object.")
            return JobStatus.from_dict(raw)
        except PermissionError as exc:
            last_err = exc
            time.sleep(0.02 * (attempt + 1))
        except json.JSONDecodeError as exc:
            last_err = exc
            time.sleep(0.02 * (attempt + 1))
    if isinstance(last_err, json.JSONDecodeError):
        raise PipelineError(f"Invalid status JSON: {last_err}") from last_err
    if last_err is not None:
        raise last_err
    raise PipelineError("Could not read status JSON.")


def _merge_job_artifacts(paths: JobPaths, base: dict[str, str]) -> dict[str, str]:
    prior: dict[str, str] = {}
    if paths.status_path.is_file():
        try:
            prior_status = read_status(paths.status_path)
            prior = {
                str(k): str(v)
                for k, v in (prior_status.artifacts or {}).items()
                if v is not None
            }
        except PipelineError:
            pass
    merged = dict(prior)
    merged.update(base)
    return merged


def _probe_duration(video_path: Path) -> float:
    """Clip length for the channel tag; 0 lets the caller fall back to cue ends."""
    try:
        return float(get_media_duration(video_path))
    except Exception as exc:  # noqa: BLE001
        logger.warning("Duration probe failed (%s); tag will follow the cues.", exc)
        return 0.0


def _subtitle_style_kwargs(
    video_path: Path,
    cover_top: float | None = None,
    cover_bottom: float | None = None,
) -> dict[str, int | str]:
    try:
        width, height = get_video_dimensions(video_path)
        return resolve_subtitle_style_for_video(
            width, height, cover_top=cover_top, cover_bottom=cover_bottom
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Subtitle style probe failed (%s); using defaults.", exc)
        return {}


def _publish_dir_for(output: Path) -> Path:
    """One folder per finished video, so ``output/`` itself stays untouched."""
    return Path(config.PUBLISH_DIR) / output.stem


def _translate_title(text: str) -> str:
    """Vietnamese version of the Douyin title, via the normal MT backend."""
    source = str(text or "").strip()
    if not source:
        return ""
    translated = translate_segments(
        [TranscriptSegment(start=0.0, end=1.0, text=source)]
    )
    return str((translated[0].translation if translated else "") or "").strip()


def _publish_prep(
    *,
    paths: JobPaths,
    status: JobStatus,
    rendered: Path,
    segments: list[TranscriptSegment],
    progress: ProgressFn | None,
) -> None:
    """
    Cover image + Reels-sized parts for the finished MP4.

    This runs after render and never fails the job: the video itself is already
    usable, and a missing cover or a failed cut must not throw it away.
    """
    from core.splitter import split_for_reels
    from core.thumbnail import generate_cover

    want_cover = bool(getattr(config, "THUMBNAIL_ENABLED", True))
    want_split = bool(getattr(config, "SPLIT_ENABLED", True))
    if not want_cover and not want_split:
        return

    _set_stage(
        paths,
        status,
        "publish",
        progress=progress,
        label="Đang tạo ảnh bìa và cắt đoạn cho Reels...",
    )
    out_dir = _publish_dir_for(rendered)

    if want_cover:
        try:
            from core.thumbnail import resolve_title

            title = resolve_title(
                status.artifacts.get("douyin_title"),
                segments,
                translate=_translate_title,
            )
            cover = generate_cover(
                rendered,
                out_dir / "cover.jpg",
                title=title,
                handle=status.artifacts.get("channel_name") or status.artifacts.get("watermark") or "",
            )
            status.artifacts["cover"] = str(cover)
            status.artifacts["cover_title"] = title
        except Exception as exc:  # noqa: BLE001
            logger.warning("Cover image failed for %s: %s", paths.job_id, exc)
            status.artifacts["cover_error"] = str(exc)[:300]

    if want_split:
        try:
            parts = split_for_reels(rendered, out_dir, segments)
            if parts:
                status.artifacts["parts"] = json.dumps(
                    [str(p.path) for p in parts], ensure_ascii=False
                )
                status.artifacts["parts_count"] = str(len(parts))
        except Exception as exc:  # noqa: BLE001
            logger.warning("Reels split failed for %s: %s", paths.job_id, exc)
            status.artifacts["split_error"] = str(exc)[:300]

    write_status(paths.status_path, status)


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


def _finish_without_speech(
    *,
    paths: JobPaths,
    status: JobStatus,
    validated: Path,
    whisper_model: str,
    whisper_device: str,
    ffmpeg_path: str,
    progress: ProgressFn | None,
) -> PipelineResult:
    """
    Music-only clip: publish the source video untouched.

    Whisper invents subtitle credits over pure music, so those cues are dropped
    upstream. With nothing real left there is nothing to translate, speak, or
    burn in — copying keeps the clip usable instead of failing the job or
    shipping invented subtitles.
    """
    _set_stage(
        paths,
        status,
        "render",
        progress=progress,
        label="Video không có lời — giữ nguyên bản gốc...",
    )
    status.dub = False
    status.replace_audio = False
    status.keep_music = False
    status.duck_original = False
    status.artifacts["no_speech"] = "true"

    if paths.output.exists():
        if paths.output.is_dir():
            raise PipelineError(
                f"output_path must be a file path, not a directory: {paths.output}"
            )
        paths.output.unlink()
    paths.output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(validated, paths.output)
    rendered = paths.output.resolve()

    status.artifacts["output"] = str(rendered)
    _publish_prep(
        paths=paths,
        status=status,
        rendered=rendered,
        segments=[],
        progress=progress,
    )
    status.status = "done"
    status.stage = "done"
    status.progress = 100.0
    status.output = str(rendered)
    status.error = None
    write_status(paths.status_path, status)
    logger.info("Job %s had no real speech; copied source video.", paths.job_id)

    return PipelineResult(
        job_id=paths.job_id,
        video=validated,
        audio=paths.audio,
        transcript=paths.transcript,
        ass=None,
        srt=None,
        output=rendered,
        status_path=paths.status_path.resolve(),
        segments=[],
        dub=None,
        mix_with_original=False,
        ffmpeg=ffmpeg_path,
        model=whisper_model,
        device=whisper_device,
        waiting_review=False,
    )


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
    if not translated:
        return _finish_without_speech(
            paths=paths,
            status=status,
            validated=validated,
            whisper_model=whisper_model,
            whisper_device=whisper_device,
            ffmpeg_path=ffmpeg_path,
            progress=progress,
        )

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

        from core.tts import resolve_edge_voice_and_prosody

        requested_voice = (
            status.artifacts.get("tts_voice")
            or status.artifacts.get("voice")
            or config.TTS_EDGE_VOICE
        )
        requested_style = (
            status.artifacts.get("tts_voice_style")
            or status.artifacts.get("voice_style")
            or "default"
        )
        rate_override = _artifact_str(status, "tts_edge_rate", "") or None
        voice_id, final_rate, final_pitch = resolve_edge_voice_and_prosody(
            requested_voice, requested_style, rate_override=rate_override
        )
        status.artifacts["tts_voice"] = voice_id
        status.artifacts["tts_voice_style"] = requested_style

        dub_result = build_dub_track(
            translated,
            paths.dub,
            work_dir=paths.tts_clips,
            total_duration=media_dur,
            edge_rate=final_rate,
            voice=voice_id,
            edge_pitch=final_pitch,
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
            def _separate_heartbeat() -> None:
                write_status(paths.status_path, status)

            reuse_artifacts = bool(getattr(config, "PIPELINE_REUSE_ARTIFACTS", True))
            try:
                if (
                    reuse_artifacts
                    and paths.instrumental.is_file()
                    and paths.instrumental.stat().st_size > 0
                ):
                    # Demucs costs ~20 min per 7 min of audio; a re-run of the
                    # later stages must not pay that again.
                    instrumental = paths.instrumental.resolve()
                    logger.info("Reusing existing instrumental: %s", instrumental)
                else:
                    if paths.instrumental.exists():
                        paths.instrumental.unlink()
                    instrumental = separate_instrumental(
                        _music_source_audio(paths, validated),
                        paths.instrumental,
                        work_dir=paths.demucs_dir,
                        on_heartbeat=_separate_heartbeat,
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

    brand_name = (
        status.artifacts.get("channel_name")
        or status.artifacts.get("feed_channel_name")
        or status.artifacts.get("watermark")
        or ""
    ).strip()
    avatar_file = (
        status.artifacts.get("channel_avatar")
        or status.artifacts.get("feed_channel_avatar")
        or status.artifacts.get("avatar_path")
        or ""
    ).strip()
    badge_pos = (status.artifacts.get("watermark_pos") or "top_center").strip()

    badge_png: Path | None = None
    if brand_name or (avatar_file and Path(avatar_file).is_file()):
        from core.ffmpeg_utils import get_video_dimensions
        from core.watermark import create_channel_badge

        try:
            dims = get_video_dimensions(validated)
            vw, vh = dims[0], dims[1]
        except Exception:
            vw, vh = 720, 1280

        badge_path = paths.root / "channel_badge.png"
        try:
            create_channel_badge(
                channel_name=brand_name,
                avatar_path=avatar_file if (avatar_file and Path(avatar_file).is_file()) else None,
                video_width=vw,
                video_height=vh,
                output_path=badge_path,
            )
            if badge_path.is_file() and badge_path.stat().st_size > 50:
                badge_png = badge_path
                status.artifacts["watermark_badge"] = str(badge_png)
        except Exception as exc:
            logger.warning("Could not create channel badge: %s", exc)

    # If image badge is active, don't duplicate plain ASS text watermark
    ass_watermark = None if badge_png else (status.artifacts.get("watermark") or None)

    sub_preset = (status.artifacts.get("subtitle_preset") or "classic_white").strip()
    status.artifacts["subtitle_preset"] = sub_preset

    cover_top_val = _artifact_optional_float(status, "cover_top")
    cover_bottom_val = _artifact_optional_float(status, "cover_bottom")

    ass_file, srt_file = generate_subtitles(
        subtitle_segments,
        paths.ass,
        paths.srt,
        watermark=ass_watermark,
        watermark_duration=_probe_duration(validated),
        subtitle_preset=sub_preset,
        **_subtitle_style_kwargs(
            validated, cover_top=cover_top_val, cover_bottom=cover_bottom_val
        ),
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

    def _render_heartbeat() -> None:
        write_status(paths.status_path, status)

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
        cover_old_subs=_artifact_bool(status, "cover_old_subs", config.COVER_OLD_SUBS),
        cover_top=_artifact_optional_float(status, "cover_top"),
        cover_bottom=_artifact_optional_float(status, "cover_bottom"),
        watermark_image=badge_png,
        watermark_pos=badge_pos,
        on_heartbeat=_render_heartbeat,
    )
    status.artifacts["output"] = str(rendered)

    _publish_prep(
        paths=paths,
        status=status,
        rendered=rendered,
        segments=subtitle_segments,
        progress=progress,
    )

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
    artifacts: dict[str, str] | None = None,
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
        artifacts=_merge_job_artifacts(
            paths,
            {
                "job_dir": str(paths.root),
                "planned_output": str(paths.output),
                "keep_music": str(bool(dub and keep_music)),
                "duck_original": str(bool(dub and duck_original)),
                "pause_for_review": str(bool(pause_for_review)),
                **{k: str(v) for k, v in (artifacts or {}).items()},
            },
        ),
    )
    write_status(paths.status_path, status)
    if progress:
        progress("Validating input...")

    try:
        _set_stage(paths, status, "audio", progress=progress, label="Extracting audio...")
        reuse = config.PIPELINE_REUSE_ARTIFACTS
        if reuse and paths.audio.is_file() and paths.audio.stat().st_size > 0:
            audio_path = paths.audio.resolve()
            if progress:
                progress("Reusing extracted audio...")
        else:
            if paths.audio.exists():
                paths.audio.unlink()
            audio_path = extract_audio(validated, paths.audio)
        status.artifacts["audio"] = str(audio_path)

        whisper_opts = _artifact_whisper_options(status)
        translated_ready: list[TranscriptSegment] | None = None
        asr_segments: list[TranscriptSegment] | None = None
        if reuse:
            loaded = _load_transcript_segments(paths)
            if loaded and _segments_have_translation(loaded):
                translated_ready = clamp_asr_segment_timestamps(loaded)
            elif loaded and any((seg.text or "").strip() for seg in loaded):
                asr_segments = loaded

        if translated_ready is None:
            if asr_segments is None:
                _set_stage(
                    paths,
                    status,
                    "transcribe",
                    progress=progress,
                    label="Transcribing Chinese speech...",
                )

                def _heartbeat() -> None:
                    write_status(paths.status_path, status)

                asr_segments = transcribe_audio(
                    audio_path,
                    language=config.SOURCE_LANGUAGE,
                    model_size=whisper_model,
                    device=whisper_device,
                    on_progress=_heartbeat,
                    **whisper_opts,
                )
            else:
                if progress:
                    progress("Reusing ASR transcript...")
                asr_segments = clamp_asr_segment_timestamps(asr_segments)

            asr_segments = drop_hallucinated_segments(asr_segments)
            if not asr_segments:
                # Music-only clip: skip translation/TTS/subtitles entirely.
                segments_to_json([], paths.transcript, overwrite=True)
                status.artifacts["segments"] = "0"
                return _finish_without_speech(
                    paths=paths,
                    status=status,
                    validated=validated,
                    whisper_model=whisper_model,
                    whisper_device=whisper_device,
                    ffmpeg_path=ffmpeg_path,
                    progress=progress,
                )

            _set_stage(
                paths,
                status,
                "translate",
                progress=progress,
                label="Translating to Vietnamese...",
            )
            translated = translate_segments(asr_segments)
            transcript_path = segments_to_json(
                translated, paths.transcript, overwrite=True
            )
            status.artifacts["transcript"] = str(transcript_path)
            status.artifacts["segments"] = str(len(translated))
        else:
            translated = translated_ready
            if progress:
                progress("Reusing translated transcript...")
            status.artifacts["transcript"] = str(paths.transcript.resolve())
            status.artifacts["segments"] = str(len(translated))

        skip_gemini = _artifact_bool(status, "skip_gemini_polish", False)
        custom_gemini_key = (status.artifacts.get("gemini_api_key") or "").strip()
        has_gemini_key = bool(custom_gemini_key or (config.GEMINI_API_KEY or "").strip())
        use_gemini = (
            not skip_gemini
            and (
                gemini_polish if gemini_polish is not None else config.GEMINI_POLISH_ENABLED
            )
            and has_gemini_key
        )
        if use_gemini:
            from core.translator_gemini import polish_segments_gemini

            _set_stage(
                paths,
                status,
                "gemini",
                progress=progress,
                label="Gemini đang sửa bản dịch...",
            )
            gemini_model_choice = (status.artifacts.get("gemini_model") or "").strip()
            try:
                translated = polish_segments_gemini(
                    translated, api_key=custom_gemini_key, model=gemini_model_choice
                )
                transcript_path = segments_to_json(
                    translated, paths.transcript, overwrite=True
                )
                status.artifacts["transcript"] = str(transcript_path)
                status.artifacts["gemini_polished"] = "true"
            except TranslationError as exc:
                if getattr(exc, "stage", None) == "gemini":
                    warn = str(exc)
                    status.artifacts["gemini_warning"] = warn
                    write_status(paths.status_path, status)
                    logger.warning("Gemini polish skipped for %s: %s", paths.job_id, warn)
                    if progress:
                        progress("Gemini lỗi — dùng bản dịch gốc: " + warn[:120])
                else:
                    raise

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
