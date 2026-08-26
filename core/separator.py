"""Separate vocals from accompaniment (local Demucs)."""

from __future__ import annotations

import logging
import shutil
import subprocess
import sys
from pathlib import Path

import config
from core.errors import SeparationError, VideoInputError
from core.ffmpeg_utils import require_ffmpeg

logger = logging.getLogger(__name__)


def _safe_cmd_for_log(cmd: list[str]) -> str:
    return " ".join(cmd)


def separate_instrumental(
    media_path: str | Path,
    output_wav: str | Path,
    *,
    work_dir: str | Path | None = None,
    model_name: str | None = None,
) -> Path:
    """
    Isolate non-vocal audio (music / SFX bed) via Demucs two-stem mode.

    Writes a WAV to ``output_wav`` (``no_vocals`` stem). First run may download
    the Demucs model weights.
    """
    source = Path(media_path).expanduser()
    destination = Path(output_wav).expanduser()
    if not source.is_file():
        raise VideoInputError(
            f"Media for separation does not exist: {source}",
            stage="separate",
        )
    if destination.exists():
        raise SeparationError(
            f"Refusing to overwrite existing file: {destination.resolve()}"
        )
    if destination.suffix.lower() != ".wav":
        raise SeparationError(
            f"Instrumental output must be .wav, got: {destination.suffix or '(none)'}"
        )

    try:
        import demucs  # noqa: F401
    except ImportError as exc:
        raise SeparationError(
            "demucs is not installed. Install with: pip install demucs"
        ) from exc

    destination.parent.mkdir(parents=True, exist_ok=True)
    scratch = Path(work_dir).expanduser() if work_dir else destination.parent / "demucs_out"
    scratch.mkdir(parents=True, exist_ok=True)

    model = (model_name or config.DEMUCS_MODEL or "htdemucs").strip() or "htdemucs"
    cmd = [
        sys.executable,
        "-m",
        "demucs",
        "--two-stems",
        "vocals",
        "-n",
        model,
        "-o",
        str(scratch.resolve()),
        str(source.resolve()),
    ]
    logger.info("Demucs separate: %s", _safe_cmd_for_log(cmd))
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=7200,
            shell=False,
        )
    except OSError as exc:
        raise SeparationError(f"Unable to run demucs: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise SeparationError("Demucs separation timed out.") from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise SeparationError(
            f"Demucs failed (exit {result.returncode})."
            + (f" Detail: {detail[-800:]}" if detail else "")
        )

    stem = source.stem
    candidates = list(scratch.rglob("no_vocals.wav")) + list(
        scratch.rglob("no_vocals.mp3")
    )
    # Prefer path under model/stem/
    preferred = scratch / model / stem / "no_vocals.wav"
    instrumental = preferred if preferred.is_file() else (candidates[0] if candidates else None)
    if instrumental is None or not instrumental.is_file():
        raise SeparationError(
            f"Demucs finished but no_vocals stem not found under {scratch}"
        )

    if instrumental.suffix.lower() == ".wav":
        shutil.copy2(instrumental, destination)
    else:
        # Convert mp3 stem to wav if needed.
        ffmpeg = require_ffmpeg()
        conv = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(instrumental.resolve()),
            "-ac",
            "2",
            "-ar",
            "44100",
            "-c:a",
            "pcm_s16le",
            "-n",
            str(destination.resolve()),
        ]
        converted = subprocess.run(
            conv, capture_output=True, text=True, check=False, timeout=600, shell=False
        )
        if converted.returncode != 0:
            detail = (converted.stderr or converted.stdout or "").strip()
            raise SeparationError(
                "Failed converting Demucs stem to WAV."
                + (f" Detail: {detail}" if detail else "")
            )

    if not destination.is_file() or destination.stat().st_size <= 0:
        raise SeparationError(f"Instrumental WAV missing or empty: {destination}")
    resolved = destination.resolve()
    logger.info("Instrumental stem: %s (%s bytes)", resolved, resolved.stat().st_size)
    return resolved
