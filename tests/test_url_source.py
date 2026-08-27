"""Tests for Phase 11 direct URL VideoSource (no platform scrape)."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from core.downloader import DirectUrlSource, is_http_url, resolve_to_local_video
from core.errors import VideoInputError


def test_is_http_url() -> None:
    assert is_http_url("https://cdn.example.com/a.mp4")
    assert is_http_url("http://example.com/x.webm")
    assert not is_http_url("input/download.mp4")
    assert not is_http_url("ftp://x/a.mp4")


def test_direct_url_blocks_platform_hosts(tmp_path: Path) -> None:
    src = DirectUrlSource()
    with pytest.raises(VideoInputError, match="Refusing platform"):
        src.obtain("https://www.youtube.com/watch?v=abc", str(tmp_path / "y.mp4"))
    with pytest.raises(VideoInputError, match="Refusing platform"):
        src.obtain("https://www.tiktok.com/@x/video/1", str(tmp_path / "z.mp4"))


def test_direct_url_download_mocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    payload = b"\x00\x00\x00\x18ftypmp42fakevideo"
    monkeypatch.setattr("core.downloader.require_ffmpeg", lambda: "ffmpeg")

    class FakeHeaders(dict):
        def get(self, key, default=None):  # noqa: ANN001
            return dict.get(self, key, default)

    class FakeResp:
        headers = FakeHeaders({"Content-Type": "video/mp4"})

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, n: int = -1) -> bytes:
            if not hasattr(self, "_buf"):
                self._buf = BytesIO(payload)
            return self._buf.read(n)

    def fake_open(request, timeout=None, context=None):  # noqa: ANN001
        assert "cdn.example.com" in request.full_url
        return FakeResp()

    dest = tmp_path / "out.mp4"
    path = DirectUrlSource(opener=fake_open).obtain(
        "https://cdn.example.com/clips/hello.mp4",
        str(dest),
    )
    assert Path(path).is_file()
    assert Path(path).read_bytes() == payload


def test_resolve_local_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"\x00\x00\x00\x18ftypmp42")
    monkeypatch.setattr("core.downloader.require_ffmpeg", lambda: "ffmpeg")
    assert resolve_to_local_video(clip) == clip.resolve()
