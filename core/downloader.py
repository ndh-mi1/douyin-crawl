"""Video input sources (local file first; URL providers can be added later)."""

from __future__ import annotations

import shutil
from abc import ABC, abstractmethod
from pathlib import Path

from config import SUPPORTED_VIDEO_EXTENSIONS
from core.errors import VideoInputError
from core.ffmpeg_utils import require_ffmpeg


class VideoSource(ABC):
    """Obtain a local video path from some source identifier."""

    @abstractmethod
    def obtain(self, source: str, output_path: str) -> str:
        """Resolve `source` into a readable local video file at/near `output_path`."""


def validate_video_input(video_path: str | Path, *, check_ffmpeg: bool = True) -> Path:
    """
    Validate a local video file for processing.

    Checks:
    - path exists and is a file
    - extension is supported
    - file is readable and non-empty
    - FFmpeg is available (optional, default True)
    """
    path = Path(video_path).expanduser()

    if not path.exists():
        raise VideoInputError(f"Video file does not exist: {path}")

    if not path.is_file():
        raise VideoInputError(f"Path is not a file: {path}")

    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_VIDEO_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_VIDEO_EXTENSIONS))
        raise VideoInputError(
            f"Unsupported video extension '{suffix or '(none)'}'. Supported: {supported}"
        )

    try:
        with path.open("rb") as handle:
            probe = handle.read(1)
    except OSError as exc:
        raise VideoInputError(f"Video file is not readable: {path} ({exc})") from exc

    if not probe:
        raise VideoInputError(f"Video file is empty: {path}")

    if path.stat().st_size <= 0:
        raise VideoInputError(f"Video file is empty: {path}")

    if check_ffmpeg:
        require_ffmpeg()

    return path.resolve()


class LocalFileSource(VideoSource):
    """Use an existing local video file (no network)."""

    def obtain(self, source: str, output_path: str) -> str:
        validated = validate_video_input(source, check_ffmpeg=True)
        destination = Path(output_path).expanduser()

        if destination.exists() and destination.resolve() == validated:
            return str(validated)

        if destination.exists() and destination.is_dir():
            raise VideoInputError(
                f"output_path must be a file path, not a directory: {destination}"
            )

        destination.parent.mkdir(parents=True, exist_ok=True)

        if destination.exists() and destination.resolve() != validated:
            # Avoid silently clobbering an unrelated existing file.
            raise VideoInputError(
                f"Refusing to overwrite existing file: {destination.resolve()}"
            )

        if destination.resolve() != validated:
            shutil.copy2(validated, destination)
            return str(destination.resolve())

        return str(validated)
