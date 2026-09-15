"""Unit tests for Duration Gate (<180s)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

import config
import webui
from core.douyin_source.service import acquire_video_meta, ingest_douyin_url
from core.douyin_source.types import AcquireResult, DouyinVideoMeta, ResolvedTarget
from core.downloader import validate_video_input
from core.errors import DouyinSourceError, VideoInputError


@pytest.fixture
def dummy_video(tmp_path: Path) -> Path:
    f = tmp_path / "test.mp4"
    f.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 100)
    return f


def test_validate_video_duration_exceeded(dummy_video: Path):
    with patch("core.ffmpeg_utils.require_ffmpeg"), patch(
        "core.ffmpeg_utils.get_media_duration", return_value=195.5
    ):
        with pytest.raises(VideoInputError, match="vượt quá giới hạn"):
            validate_video_input(dummy_video, check_ffmpeg=True, max_duration_s=180.0)


def test_validate_video_duration_within_limit(dummy_video: Path):
    with patch("core.ffmpeg_utils.require_ffmpeg"), patch(
        "core.ffmpeg_utils.get_media_duration", return_value=120.0
    ):
        res = validate_video_input(dummy_video, check_ffmpeg=True, max_duration_s=180.0)
        assert res.resolve() == dummy_video.resolve()


def test_validate_video_duration_disabled(dummy_video: Path):
    with patch("core.ffmpeg_utils.require_ffmpeg"), patch(
        "core.ffmpeg_utils.get_media_duration", return_value=500.0
    ):
        # check_duration=False disables the check
        res = validate_video_input(
            dummy_video, check_ffmpeg=True, check_duration=False, max_duration_s=180.0
        )
        assert res.resolve() == dummy_video.resolve()


def test_douyin_ingest_early_rejection_over_180s(tmp_path: Path):
    meta_long = DouyinVideoMeta(
        video_id="long123",
        title="Long Video",
        webpage_url="https://www.douyin.com/video/long123",
        duration_s=240.0,  # 4 minutes > 180s
    )
    mock_engine = MagicMock()
    target = ResolvedTarget(kind="video", raw_url="https://www.douyin.com/video/long123", video_id="long123")

    with patch("core.douyin_source.service.expand_douyin_url", return_value="https://www.douyin.com/video/long123"), \
         patch("core.douyin_source.service.reject_if_note"), \
         patch("core.douyin_source.service.resolve_douyin_url", return_value=target), \
         patch("core.douyin_source.service.discover_videos", return_value=[meta_long]):

        with pytest.raises(DouyinSourceError, match="vượt quá giới hạn"):
            ingest_douyin_url(
                "https://www.douyin.com/video/long123",
                strategy=mock_engine,
                out_dir=tmp_path,
            )

        # Ensure engine.acquire was never called (early reject!)
        mock_engine.acquire.assert_not_called()


def test_douyin_acquire_meta_early_rejection_over_180s(tmp_path: Path):
    meta_long = DouyinVideoMeta(
        video_id="long456",
        title="Long Video 2",
        webpage_url="https://www.douyin.com/video/long456",
        duration_s=181.0,
    )
    mock_engine = MagicMock()

    with pytest.raises(DouyinSourceError, match="vượt quá giới hạn"):
        acquire_video_meta(meta_long, strategy=mock_engine, out_dir=tmp_path)

    mock_engine.acquire.assert_not_called()


def test_webui_upload_rejects_over_180s(dummy_video: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    jobs = tmp_path / "jobs"
    out = tmp_path / "output"
    jobs.mkdir()
    out.mkdir()
    monkeypatch.setattr(config, "JOBS_DIR", jobs)
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(config, "TEMP_DIR", tmp_path / "temp")
    monkeypatch.setattr(webui.config, "JOBS_DIR", jobs)
    monkeypatch.setattr(webui.config, "OUTPUT_DIR", out)
    monkeypatch.setattr(webui.config, "TEMP_DIR", tmp_path / "temp")

    app = webui.create_app()
    client = TestClient(app)
    with patch("core.ffmpeg_utils.get_media_duration", return_value=190.0):
        with open(dummy_video, "rb") as fh:
            resp = client.post(
                "/api/jobs",
                files={"video": ("long_video.mp4", fh, "video/mp4")},
                data={"audio_mode": "duck"},
            )
        assert resp.status_code == 400
        assert "vượt quá giới hạn" in resp.json()["detail"]
