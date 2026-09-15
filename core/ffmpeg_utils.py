"""FFmpeg availability helpers."""

from __future__ import annotations

import os
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

import config
from core.errors import FFmpegError


def get_bundled_ffmpeg() -> str | None:
    """Return path to bundled ffmpeg if present."""
    bin_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    local_bin = Path(config.PROJECT_ROOT) / "bin" / bin_name
    if local_bin.is_file():
        return str(local_bin.resolve())
    return None


def get_bundled_ffprobe() -> str | None:
    """Return path to bundled ffprobe if present."""
    bin_name = "ffprobe.exe" if os.name == "nt" else "ffprobe"
    local_bin = Path(config.PROJECT_ROOT) / "bin" / bin_name
    if local_bin.is_file():
        return str(local_bin.resolve())
    return None


@lru_cache(maxsize=1)
def find_ffmpeg() -> str:
    """Return path to the ffmpeg executable, checking local bin first, then PATH."""
    # 1. Environment variable override
    env_path = os.getenv("FFMPEG_PATH")
    if env_path and Path(env_path).is_file():
        return str(Path(env_path).resolve())

    # 2. Local bundled bin/ directory in project root
    bundled = get_bundled_ffmpeg()
    if bundled:
        return bundled

    # 3. System PATH
    path = shutil.which("ffmpeg")
    if not path:
        raise FFmpegError(
            "FFmpeg was not found on PATH or in the app's bin/ folder. "
            "Install FFmpeg for Windows or place ffmpeg.exe into the bin/ folder."
        )
    return path


@lru_cache(maxsize=1)
def find_ffprobe() -> str:
    """Return path to ffprobe, checking local bin first, then PATH."""
    # 1. Environment variable override
    env_path = os.getenv("FFPROBE_PATH")
    if env_path and Path(env_path).is_file():
        return str(Path(env_path).resolve())

    # 2. Local bundled bin/ directory in project root
    bundled = get_bundled_ffprobe()
    if bundled:
        return bundled

    # 3. System PATH
    path = shutil.which("ffprobe")
    if not path:
        raise FFmpegError(
            "ffprobe was not found on PATH or in the app's bin/ folder. "
            "Install a full FFmpeg build that includes ffprobe or place ffprobe.exe into bin/."
        )
    return path


def require_ffmpeg() -> str:
    """Verify FFmpeg exists and can run `-version`."""
    ffmpeg_path = find_ffmpeg()
    try:
        result = subprocess.run(
            [ffmpeg_path, "-version"],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except OSError as exc:
        raise FFmpegError(f"Unable to execute FFmpeg at '{ffmpeg_path}': {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise FFmpegError("FFmpeg -version timed out.") from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise FFmpegError(
            f"FFmpeg returned exit code {result.returncode}."
            + (f" Detail: {detail}" if detail else "")
        )
    return ffmpeg_path


def get_media_duration(path: str | Path) -> float:
    """Return media duration in seconds via ffprobe."""
    media = Path(path).expanduser()
    if not media.is_file():
        raise FFmpegError(f"Media file not found for duration probe: {media}")
    ffprobe = find_ffprobe()
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(media.resolve()),
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
            shell=False,
        )
    except OSError as exc:
        raise FFmpegError(f"Unable to execute ffprobe: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise FFmpegError("ffprobe duration probe timed out.") from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise FFmpegError(
            f"ffprobe failed for '{media}' (exit {result.returncode})."
            + (f" Detail: {detail}" if detail else "")
        )
    raw = (result.stdout or "").strip()
    try:
        duration = float(raw)
    except ValueError as exc:
        raise FFmpegError(f"ffprobe returned non-numeric duration: {raw!r}") from exc
    if duration < 0:
        raise FFmpegError(f"ffprobe returned negative duration: {duration}")
    return duration


def get_video_dimensions(path: str | Path) -> tuple[int, int]:
    """Return (width, height) in pixels via ffprobe."""
    media = Path(path).expanduser()
    if not media.is_file():
        raise FFmpegError(f"Media file not found for dimension probe: {media}")
    ffprobe = find_ffprobe()
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=width,height",
        "-of",
        "csv=p=0:s=x",
        str(media.resolve()),
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
            shell=False,
        )
    except OSError as exc:
        raise FFmpegError(f"Unable to execute ffprobe: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise FFmpegError("ffprobe dimension probe timed out.") from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise FFmpegError(
            f"ffprobe failed for '{media}' (exit {result.returncode})."
            + (f" Detail: {detail}" if detail else "")
        )
    raw = (result.stdout or "").strip()
    if "x" not in raw:
        raise FFmpegError(f"ffprobe returned unexpected dimensions: {raw!r}")
    w_str, h_str = raw.split("x", 1)
    try:
        width = int(w_str)
        height = int(h_str)
    except ValueError as exc:
        raise FFmpegError(f"ffprobe returned non-integer dimensions: {raw!r}") from exc
    if width <= 0 or height <= 0:
        raise FFmpegError(f"ffprobe returned invalid dimensions: {width}x{height}")
    return width, height
