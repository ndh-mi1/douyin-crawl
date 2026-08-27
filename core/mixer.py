"""Mix original audio with a Vietnamese dub track via FFmpeg."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path

import config
from core.audio_mix import build_dub_mix_filter
from core.errors import RenderError, VideoInputError
from core.ffmpeg_utils import require_ffmpeg

logger = logging.getLogger(__name__)


def _safe_cmd_for_log(cmd: list[str]) -> str:
    return " ".join(cmd)


def mix_dub_audio(
    original_path: str | Path,
    dub_path: str | Path,
    output_path: str | Path,
    *,
    original_volume: float | None = None,
    dub_volume: float | None = None,
) -> Path:
    """
    Mix original media audio with a dub WAV into one PCM WAV.

    `original_path` may be a video or audio file (FFmpeg reads its audio stream).
    Volumes default to bed/original and dub config (see ``MUSIC_BED_VOLUME`` /
    ``DUB_TTS_VOLUME`` / ``DUB_ORIGINAL_VOLUME`` depending on caller).
    """
    original = Path(original_path).expanduser()
    dub = Path(dub_path).expanduser()
    destination = Path(output_path).expanduser()

    if not original.is_file():
        raise VideoInputError(
            f"Original media does not exist or is not a file: {original}",
            stage="mix",
        )
    if not dub.is_file():
        raise RenderError(f"Dub audio file does not exist: {dub}")
    if destination.exists():
        if destination.is_dir():
            raise RenderError(
                f"output_path must be a file path, not a directory: {destination}"
            )
        raise RenderError(
            f"Refusing to overwrite existing file: {destination.resolve()}"
        )
    if destination.suffix.lower() != ".wav":
        raise RenderError(
            f"Mixed audio must use a .wav extension, got: {destination.suffix or '(none)'}"
        )

    ovol = (
        config.DUB_ORIGINAL_VOLUME
        if original_volume is None
        else float(original_volume)
    )
    dvol = config.DUB_TTS_VOLUME if dub_volume is None else float(dub_volume)

    destination.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = require_ffmpeg()
    graph = build_dub_mix_filter(ovol, dvol)
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(original.resolve()),
        "-i",
        str(dub.resolve()),
        "-filter_complex",
        graph,
        "-map",
        "[aout]",
        "-c:a",
        "pcm_s16le",
        "-ar",
        str(max(8000, int(config.OUTPUT_AUDIO_SAMPLE_RATE or 48000))),
        "-n",
        str(destination.resolve()),
    ]
    logger.info("FFmpeg mix_dub_audio: %s", _safe_cmd_for_log(cmd))
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=1800,
            shell=False,
        )
    except OSError as exc:
        raise RenderError(f"Unable to execute FFmpeg for audio mix: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise RenderError("FFmpeg audio mix timed out.") from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RenderError(
            f"FFmpeg failed while mixing dub audio (exit {result.returncode})."
            + (f" Detail: {detail}" if detail else "")
        )
    if not destination.is_file() or destination.stat().st_size <= 0:
        raise RenderError(
            f"FFmpeg reported success but mixed audio is missing or empty: {destination}"
        )
    resolved = destination.resolve()
    logger.info("Mixed dub audio: %s (%s bytes)", resolved, resolved.stat().st_size)
    return resolved
