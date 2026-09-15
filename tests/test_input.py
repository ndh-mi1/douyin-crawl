"""Unit tests for Phase 1: local video input validation."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from config import SUPPORTED_VIDEO_EXTENSIONS
from core.downloader import LocalFileSource, validate_video_input
from core.errors import FFmpegError, VideoInputError
from core.ffmpeg_utils import find_ffmpeg, require_ffmpeg


@pytest.fixture
def sample_video(tmp_path: Path) -> Path:
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42fake")
    return path


def test_validate_missing_file(tmp_path: Path) -> None:
    missing = tmp_path / "nope.mp4"
    with pytest.raises(VideoInputError, match="does not exist"):
        validate_video_input(missing, check_ffmpeg=False)


def test_validate_directory_rejected(tmp_path: Path) -> None:
    with pytest.raises(VideoInputError, match="not a file"):
        validate_video_input(tmp_path, check_ffmpeg=False)


def test_validate_unsupported_extension(tmp_path: Path) -> None:
    bad = tmp_path / "clip.avi"
    bad.write_bytes(b"data")
    with pytest.raises(VideoInputError, match="Unsupported video extension"):
        validate_video_input(bad, check_ffmpeg=False)


def test_validate_empty_file(tmp_path: Path) -> None:
    empty = tmp_path / "empty.mp4"
    empty.write_bytes(b"")
    with pytest.raises(VideoInputError, match="empty"):
        validate_video_input(empty, check_ffmpeg=False)


def test_validate_supported_extensions(tmp_path: Path) -> None:
    assert SUPPORTED_VIDEO_EXTENSIONS == {".mp4", ".mov", ".mkv", ".webm"}
    for ext in SUPPORTED_VIDEO_EXTENSIONS:
        path = tmp_path / f"clip{ext}"
        path.write_bytes(b"fake-video")
        resolved = validate_video_input(path, check_ffmpeg=False)
        assert resolved == path.resolve()


def test_validate_unreadable_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "locked.mp4"
    path.write_bytes(b"data")
    real_open = Path.open

    def fake_open(self: Path, *args, **kwargs):
        if self.resolve() == path.resolve():
            raise OSError("access denied")
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fake_open)
    with pytest.raises(VideoInputError, match="not readable"):
        validate_video_input(path, check_ffmpeg=False)


def test_validate_requires_ffmpeg_when_enabled(sample_video: Path) -> None:
    with patch("core.downloader.require_ffmpeg", side_effect=FFmpegError("missing")):
        with pytest.raises(FFmpegError, match="missing"):
            validate_video_input(sample_video, check_ffmpeg=True)


def test_validate_skips_ffmpeg_when_disabled(sample_video: Path) -> None:
    resolved = validate_video_input(sample_video, check_ffmpeg=False)
    assert resolved == sample_video.resolve()


def test_local_file_source_returns_resolved_path(sample_video: Path, tmp_path: Path) -> None:
    dest = tmp_path / "job" / "input.mp4"
    with patch("core.downloader.require_ffmpeg", return_value="ffmpeg"):
        result = LocalFileSource().obtain(str(sample_video), str(dest))
    assert Path(result) == dest.resolve()
    assert dest.is_file()
    assert dest.read_bytes() == sample_video.read_bytes()


def test_local_file_source_refuses_overwrite(sample_video: Path, tmp_path: Path) -> None:
    dest = tmp_path / "existing.mp4"
    dest.write_bytes(b"other-content")
    with patch("core.downloader.require_ffmpeg", return_value="ffmpeg"):
        with pytest.raises(VideoInputError, match="Refusing to overwrite"):
            LocalFileSource().obtain(str(sample_video), str(dest))


def test_find_ffmpeg_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    find_ffmpeg.cache_clear()
    monkeypatch.setattr("core.ffmpeg_utils.shutil.which", lambda _name: None)
    monkeypatch.setattr("core.ffmpeg_utils.get_bundled_ffmpeg", lambda: None)
    with pytest.raises(FFmpegError, match="not found"):
        find_ffmpeg()
    find_ffmpeg.cache_clear()


def test_require_ffmpeg_success_when_present() -> None:
    """Integration check against the machine PATH (skipped logic if absent)."""
    try:
        path = require_ffmpeg()
    except FFmpegError:
        pytest.skip("FFmpeg not installed on this machine")
    assert path
    assert "ffmpeg" in Path(path).name.lower()
