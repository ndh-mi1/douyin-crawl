"""Unit tests for Demucs instrumental separation (mocked)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.errors import SeparationError, VideoInputError
from core.separator import separate_instrumental


def test_separate_missing_source(tmp_path: Path) -> None:
    with pytest.raises(VideoInputError):
        separate_instrumental(tmp_path / "gone.wav", tmp_path / "out.wav")


def test_separate_instrumental_mocked(tmp_path: Path) -> None:
    src = tmp_path / "clip.wav"
    src.write_bytes(b"RIFF")
    out = tmp_path / "instrumental.wav"
    work = tmp_path / "demucs"
    stem_dir = work / "htdemucs" / "clip"
    stem_dir.mkdir(parents=True)
    (stem_dir / "no_vocals.wav").write_bytes(b"RIFFNOVOC")

def _fake_popen(returncode: int, *, polls_running: int = 0):
    """Build a Popen stub that reports `polls_running` busy polls, then exits."""

    def factory(cmd, **kwargs):
        assert "demucs" in cmd
        assert "--two-stems" in cmd
        assert kwargs.get("shell") is False
        proc = MagicMock()
        proc.poll.side_effect = [None] * polls_running + [returncode] * 50
        proc.returncode = returncode
        proc.communicate.return_value = (
            "",
            "boom" if returncode else "",
        )
        return proc

    return factory


def test_separate_instrumental_mocked(tmp_path: Path) -> None:
    src = tmp_path / "clip.wav"
    src.write_bytes(b"RIFF")
    out = tmp_path / "instrumental.wav"
    work = tmp_path / "demucs"
    stem_dir = work / "htdemucs" / "clip"
    stem_dir.mkdir(parents=True)
    (stem_dir / "no_vocals.wav").write_bytes(b"RIFFNOVOC")

    with (
        patch("core.separator.subprocess.Popen", side_effect=_fake_popen(0)),
        patch("core.separator.time.sleep"),
    ):
        result = separate_instrumental(src, out, work_dir=work, model_name="htdemucs")

    assert result == out.resolve()
    assert out.read_bytes().startswith(b"RIFF")


def test_separate_emits_heartbeats_while_running(tmp_path: Path) -> None:
    src = tmp_path / "clip.wav"
    src.write_bytes(b"RIFF")
    out = tmp_path / "instrumental.wav"
    work = tmp_path / "demucs"
    stem_dir = work / "htdemucs" / "clip"
    stem_dir.mkdir(parents=True)
    (stem_dir / "no_vocals.wav").write_bytes(b"RIFFNOVOC")

    beats: list[int] = []
    clock = iter(range(0, 4000, 25))

    with (
        patch(
            "core.separator.subprocess.Popen",
            side_effect=_fake_popen(0, polls_running=3),
        ),
        patch("core.separator.time.sleep"),
        patch("core.separator.time.monotonic", side_effect=lambda: next(clock)),
    ):
        separate_instrumental(
            src,
            out,
            work_dir=work,
            model_name="htdemucs",
            on_heartbeat=lambda: beats.append(1),
        )

    assert len(beats) == 3


def test_separate_demucs_failure(tmp_path: Path) -> None:
    src = tmp_path / "clip.wav"
    src.write_bytes(b"RIFF")
    with (
        patch("core.separator.subprocess.Popen", side_effect=_fake_popen(1)),
        patch("core.separator.time.sleep"),
    ):
        with pytest.raises(SeparationError, match="Demucs failed"):
            separate_instrumental(src, tmp_path / "out.wav", work_dir=tmp_path / "d")
