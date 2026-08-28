"""FFmpeg audio extraction (mono PCM WAV @ 16 kHz)."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

from core.errors import FFmpegError, VideoInputError
from core.ffmpeg_utils import require_ffmpeg

logger = logging.getLogger(__name__)

AUDIO_SAMPLE_RATE = 16_000
AUDIO_CHANNELS = 1


def _safe_cmd_for_log(cmd: list[str]) -> str:
    """Join argv for logs without shell quoting tricks."""
    return " ".join(cmd)


def extract_audio(
    video_path: str | Path,
    output_path: str | Path,
    *,
    sample_rate: int | None = None,
    channels: int | None = None,
) -> Path:
    """
    Extract PCM WAV audio from a local video file.

    Defaults to mono 16 kHz for ASR. Music separation must pass the source rate
    and stereo instead, or the instrumental bed loses everything above 8 kHz and
    sounds muffled.

    Raises:
        VideoInputError: missing/invalid paths or refuse overwrite
        FFmpegError: FFmpeg missing or non-zero exit
    """
    source = Path(video_path).expanduser()
    destination = Path(output_path).expanduser()

    if not source.exists():
        raise VideoInputError(
            f"Video file does not exist: {source}",
            stage="extract_audio",
        )
    if not source.is_file():
        raise VideoInputError(
            f"Video path is not a file: {source}",
            stage="extract_audio",
        )

    if destination.exists():
        if destination.is_dir():
            raise VideoInputError(
                f"output_path must be a file path, not a directory: {destination}",
                stage="extract_audio",
            )
        raise VideoInputError(
            f"Refusing to overwrite existing file: {destination.resolve()}",
            stage="extract_audio",
        )

    if destination.suffix.lower() != ".wav":
        raise VideoInputError(
            f"Audio output must use a .wav extension, got: {destination.suffix or '(none)'}",
            stage="extract_audio",
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_path = require_ffmpeg()

    cmd = [
        ffmpeg_path,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(source.resolve()),
        "-vn",
        "-ac",
        str(int(channels or AUDIO_CHANNELS)),
        "-ar",
        str(int(sample_rate or AUDIO_SAMPLE_RATE)),
        "-c:a",
        "pcm_s16le",
        "-n",
        str(destination.resolve()),
    ]

    logger.info("FFmpeg extract_audio: %s", _safe_cmd_for_log(cmd))

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=3600,
            shell=False,
        )
    except OSError as exc:
        raise FFmpegError(
            f"Unable to execute FFmpeg for audio extraction: {exc}",
            stage="extract_audio",
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise FFmpegError(
            "FFmpeg audio extraction timed out.",
            stage="extract_audio",
        ) from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise FFmpegError(
            "FFmpeg failed while extracting audio "
            f"(exit {result.returncode})."
            + (f" Detail: {detail}" if detail else ""),
            stage="extract_audio",
        )

    if not destination.is_file() or destination.stat().st_size <= 0:
        raise FFmpegError(
            f"FFmpeg reported success but audio output is missing or empty: {destination}",
            stage="extract_audio",
        )

    resolved = destination.resolve()
    logger.info("Audio extracted: %s (%s bytes)", resolved, resolved.stat().st_size)
    return resolved
