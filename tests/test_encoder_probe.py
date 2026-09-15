"""Hardware encoder selection: real probe, caching, and libx264 fallback."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import config
from core.encoder_probe import (
    encoder_quality_args,
    list_encoders,
    resolve_video_encoder,
)


def _use_temp_cache(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(config, "TEMP_DIR", tmp_path, raising=False)
    monkeypatch.setattr(config, "OUTPUT_VIDEO_ENCODER", "auto", raising=False)


def test_quality_args_use_cq_for_nvenc_and_crf_for_x264() -> None:
    nvenc = encoder_quality_args("h264_nvenc", 20)
    assert "-crf" not in nvenc
    assert nvenc[nvenc.index("-cq") + 1] == "20"
    assert nvenc[nvenc.index("-rc") + 1] == "vbr"
    assert encoder_quality_args("libx264", 20) == ["-crf", "20"]


def test_list_encoders_parses_ffmpeg_table() -> None:
    table = (
        "Encoders:\n"
        " V....D libx264              libx264 H.264\n"
        " V....D h264_nvenc           NVIDIA NVENC H.264 encoder\n"
    )
    with (
        patch("core.encoder_probe.require_ffmpeg", return_value="ffmpeg"),
        patch(
            "core.encoder_probe.subprocess.run",
            return_value=type("P", (), {"stdout": table, "returncode": 0})(),
        ),
    ):
        names = list_encoders()
    assert {"libx264", "h264_nvenc"} <= names


def test_resolve_picks_hardware_when_the_probe_really_encodes(
    tmp_path: Path, monkeypatch
) -> None:
    _use_temp_cache(tmp_path, monkeypatch)
    with (
        patch("core.encoder_probe.list_encoders", return_value={"libx264", "h264_nvenc"}),
        patch("core.encoder_probe._probe_encoder", return_value=True) as probe,
    ):
        assert resolve_video_encoder(refresh=True) == "h264_nvenc"
    assert probe.call_args.args[0] == "h264_nvenc"


def test_resolve_falls_back_to_libx264_when_the_probe_fails(
    tmp_path: Path, monkeypatch
) -> None:
    """A listed encoder whose driver is missing must not reach a real render."""
    _use_temp_cache(tmp_path, monkeypatch)
    with (
        patch("core.encoder_probe.list_encoders", return_value={"libx264", "h264_nvenc"}),
        patch("core.encoder_probe._probe_encoder", return_value=False),
    ):
        assert resolve_video_encoder(refresh=True) == "libx264"


def test_resolve_caches_the_verdict(tmp_path: Path, monkeypatch) -> None:
    _use_temp_cache(tmp_path, monkeypatch)
    with (
        patch("core.encoder_probe.list_encoders", return_value={"h264_nvenc"}),
        patch("core.encoder_probe._probe_encoder", return_value=True),
    ):
        resolve_video_encoder(refresh=True)

    with patch("core.encoder_probe._probe_encoder") as probe:
        assert resolve_video_encoder() == "h264_nvenc"
    probe.assert_not_called()


def test_explicit_encoder_skips_the_probe(tmp_path: Path, monkeypatch) -> None:
    _use_temp_cache(tmp_path, monkeypatch)
    monkeypatch.setattr(config, "OUTPUT_VIDEO_ENCODER", "libx264", raising=False)
    with patch("core.encoder_probe._probe_encoder") as probe:
        assert resolve_video_encoder() == "libx264"
    probe.assert_not_called()
