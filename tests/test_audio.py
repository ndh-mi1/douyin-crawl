"""Unit tests for Phase 2: FFmpeg audio extraction."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.audio import extract_audio
from core.errors import FFmpegError, VideoInputError


@pytest.fixture
def sample_video(tmp_path: Path) -> Path:
    path = tmp_path / "clip.mp4"
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42fake")
    return path


def test_extract_audio_missing_video(tmp_path: Path) -> None:
    missing = tmp_path / "gone.mp4"
    out = tmp_path / "out.wav"
    with pytest.raises(VideoInputError, match="does not exist"):
        extract_audio(missing, out)


def test_extract_audio_rejects_directory_output(sample_video: Path, tmp_path: Path) -> None:
    with pytest.raises(VideoInputError, match="not a directory"):
        extract_audio(sample_video, tmp_path)


def test_extract_audio_refuses_overwrite(sample_video: Path, tmp_path: Path) -> None:
    existing = tmp_path / "audio.wav"
    existing.write_bytes(b"RIFF")
    with pytest.raises(VideoInputError, match="Refusing to overwrite"):
        extract_audio(sample_video, existing)


def test_extract_audio_requires_wav_extension(sample_video: Path, tmp_path: Path) -> None:
    with pytest.raises(VideoInputError, match="\\.wav"):
        extract_audio(sample_video, tmp_path / "audio.mp3")


def test_extract_audio_ffmpeg_nonzero_exit(sample_video: Path, tmp_path: Path) -> None:
    out = tmp_path / "job" / "audio.wav"
    fake = MagicMock(
        returncode=1,
        stderr="Conversion failed",
        stdout="",
    )
    with (
        patch("core.audio.require_ffmpeg", return_value="ffmpeg"),
        patch("core.audio.subprocess.run", return_value=fake) as run_mock,
    ):
        with pytest.raises(FFmpegError, match="exit 1"):
            extract_audio(sample_video, out)

    run_mock.assert_called_once()
    cmd = run_mock.call_args.args[0]
    assert cmd[0] == "ffmpeg"
    assert "-ac" in cmd and "1" in cmd
    assert "-ar" in cmd and "16000" in cmd
    assert "pcm_s16le" in cmd
    assert "-n" in cmd
    assert run_mock.call_args.kwargs.get("shell") is False


def test_extract_audio_success_mocked(sample_video: Path, tmp_path: Path) -> None:
    out = tmp_path / "job" / "audio.wav"

    def fake_run(cmd, **_kwargs):
        Path(cmd[-1]).write_bytes(b"RIFF....WAVEfmt ")
        return MagicMock(returncode=0, stderr="", stdout="")

    with (
        patch("core.audio.require_ffmpeg", return_value="ffmpeg"),
        patch("core.audio.subprocess.run", side_effect=fake_run),
    ):
        result = extract_audio(sample_video, out)

    assert result == out.resolve()
    assert out.is_file()


def test_extract_audio_empty_output_after_success(
    sample_video: Path, tmp_path: Path
) -> None:
    out = tmp_path / "empty.wav"
    fake = MagicMock(returncode=0, stderr="", stdout="")

    with (
        patch("core.audio.require_ffmpeg", return_value="ffmpeg"),
        patch("core.audio.subprocess.run", return_value=fake),
    ):
        # FFmpeg "succeeds" but never writes the file
        with pytest.raises(FFmpegError, match="missing or empty"):
            extract_audio(sample_video, out)


def test_extract_audio_timeout(sample_video: Path, tmp_path: Path) -> None:
    out = tmp_path / "audio.wav"
    with (
        patch("core.audio.require_ffmpeg", return_value="ffmpeg"),
        patch(
            "core.audio.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd=["ffmpeg"], timeout=1),
        ),
    ):
        with pytest.raises(FFmpegError, match="timed out"):
            extract_audio(sample_video, out)


def test_extract_audio_integration_with_real_ffmpeg(tmp_path: Path) -> None:
    """Create a 1s sample with FFmpeg, then extract WAV (skips if FFmpeg missing)."""
    from core.ffmpeg_utils import require_ffmpeg
    from core.errors import FFmpegError as FFErr

    try:
        ffmpeg = require_ffmpeg()
    except FFErr:
        pytest.skip("FFmpeg not available")

    video = tmp_path / "sample.mp4"
    create = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=1",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=320x240:d=1",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        "-shortest",
        "-y",
        str(video),
    ]
    created = subprocess.run(create, capture_output=True, text=True, check=False)
    if created.returncode != 0 or not video.is_file():
        pytest.skip(f"Could not create sample video: {created.stderr}")

    wav = tmp_path / "extracted.wav"
    result = extract_audio(video, wav)
    assert result == wav.resolve()
    assert wav.stat().st_size > 44  # larger than empty WAV header
    # PCM WAV typically starts with RIFF
    assert wav.read_bytes()[:4] == b"RIFF"
