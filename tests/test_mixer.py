"""Unit tests for Phase 7: dub audio mix (mocked FFmpeg)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.errors import RenderError, VideoInputError
from core.mixer import mix_dub_audio
from core.renderer import render_subtitle


@pytest.fixture
def sample_video(tmp_path: Path) -> Path:
    path = tmp_path / "in.mp4"
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42fake")
    return path


@pytest.fixture
def sample_dub(tmp_path: Path) -> Path:
    path = tmp_path / "dub.wav"
    path.write_bytes(b"RIFF....WAVEfmt ")
    return path


@pytest.fixture
def sample_ass(tmp_path: Path) -> Path:
    path = tmp_path / "subs.ass"
    path.write_text(
        "[Script Info]\nScriptType: v4.00+\n\n"
        "[Events]\nDialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,Hi\n",
        encoding="utf-8",
    )
    return path


def test_mix_missing_original(tmp_path: Path, sample_dub: Path) -> None:
    with pytest.raises(VideoInputError, match="does not exist"):
        mix_dub_audio(tmp_path / "gone.mp4", sample_dub, tmp_path / "mix.wav")


def test_mix_refuses_overwrite(
    sample_video: Path, sample_dub: Path, tmp_path: Path
) -> None:
    out = tmp_path / "mix.wav"
    out.write_bytes(b"x")
    with pytest.raises(RenderError, match="Refusing to overwrite"):
        mix_dub_audio(sample_video, sample_dub, out)


def test_mix_success_mocked(
    sample_video: Path, sample_dub: Path, tmp_path: Path
) -> None:
    out = tmp_path / "job" / "mix.wav"

    def fake_run(cmd, **kwargs):
        assert kwargs.get("shell") is False
        Path(cmd[-1]).parent.mkdir(parents=True, exist_ok=True)
        Path(cmd[-1]).write_bytes(b"RIFFMIX")
        return MagicMock(returncode=0, stderr="", stdout="")

    with (
        patch("core.mixer.require_ffmpeg", return_value="ffmpeg"),
        patch("core.mixer.subprocess.run", side_effect=fake_run) as run_mock,
        patch("core.mixer.config.DUB_ORIGINAL_VOLUME", 0.04),
        patch("core.mixer.config.DUB_TTS_VOLUME", 1.15),
    ):
        result = mix_dub_audio(sample_video, sample_dub, out)

    assert result == out.resolve()
    cmd = run_mock.call_args.args[0]
    assert cmd[0] == "ffmpeg"
    assert "-filter_complex" in cmd
    fc = cmd[cmd.index("-filter_complex") + 1]
    assert "volume=0.04" in fc or "volume=0.06" in fc
    assert "amix=inputs=2" in fc or "sidechaincompress" in fc
    assert "-n" in cmd


def _success_popen(cmd, **kwargs):
    Path(cmd[-1]).parent.mkdir(parents=True, exist_ok=True)
    Path(cmd[-1]).write_bytes(b"mp4data")
    proc = MagicMock()
    proc.poll.return_value = 0
    proc.returncode = 0
    proc.communicate.return_value = ("", "")
    return proc


def test_render_mix_with_original_mocked(
    sample_video: Path, sample_ass: Path, sample_dub: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out.mp4"

    with (
        patch("core.renderer.require_ffmpeg", return_value="ffmpeg"),
        patch("core.renderer.subprocess.Popen", side_effect=_success_popen) as popen_mock,
        patch("core.renderer.time.sleep"),
        patch("core.renderer.config.COVER_OLD_SUBS", False),
        patch("core.renderer.config.DUB_ORIGINAL_VOLUME", 0.15),
        patch("core.renderer.config.DUB_TTS_VOLUME", 1.0),
    ):
        render_subtitle(
            sample_video,
            sample_ass,
            out,
            audio_path=sample_dub,
            mix_with_original=True,
        )

    cmd = popen_mock.call_args.args[0]
    assert "-filter_complex" in cmd
    fc = cmd[cmd.index("-filter_complex") + 1]
    assert "[vout]" in fc
    assert "[aout]" in fc
    assert "volume=0.15" in fc or "sidechaincompress" in fc
    assert "-map" in cmd and "[aout]" in cmd


def test_render_mix_requires_audio(
    sample_video: Path, sample_ass: Path, tmp_path: Path
) -> None:
    with pytest.raises(RenderError, match="mix_with_original"):
        render_subtitle(
            sample_video,
            sample_ass,
            tmp_path / "out.mp4",
            mix_with_original=True,
        )
