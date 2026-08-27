"""FFmpeg availability helpers."""

from __future__ import annotations

import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

from core.errors import FFmpegError


@lru_cache(maxsize=1)
def find_ffmpeg() -> str:
    """Return path to the ffmpeg executable, or raise FFmpegError."""
    path = shutil.which("ffmpeg")
    if not path:
        raise FFmpegError(
            "FFmpeg was not found on PATH. "
            "Install FFmpeg for Windows and ensure `ffmpeg` is available in a new terminal. "
            "Example (winget): winget install Gyan.FFmpeg"
        )
    return path


@lru_cache(maxsize=1)
def find_ffprobe() -> str:
    """Return path to ffprobe, or raise FFmpegError."""
    path = shutil.which("ffprobe")
    if not path:
        raise FFmpegError(
            "ffprobe was not found on PATH. "
            "Install a full FFmpeg build that includes ffprobe."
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
