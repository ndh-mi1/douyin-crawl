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

    def fake_run(cmd, **kwargs):
        assert "demucs" in cmd
        assert "--two-stems" in cmd
        assert kwargs.get("shell") is False
        return MagicMock(returncode=0, stderr="", stdout="")

    with patch("core.separator.subprocess.run", side_effect=fake_run):
        result = separate_instrumental(src, out, work_dir=work, model_name="htdemucs")

    assert result == out.resolve()
    assert out.read_bytes().startswith(b"RIFF")


def test_separate_demucs_failure(tmp_path: Path) -> None:
    src = tmp_path / "clip.wav"
    src.write_bytes(b"RIFF")
    with patch(
        "core.separator.subprocess.run",
        return_value=MagicMock(returncode=1, stderr="boom", stdout=""),
    ):
        with pytest.raises(SeparationError, match="Demucs failed"):
            separate_instrumental(src, tmp_path / "out.wav", work_dir=tmp_path / "d")
