"""Tests for Phase 12 batch processing."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from core.batch import collect_batch_videos, run_batch
from core.errors import PipelineError
from core.pipeline import PipelineResult
from core.transcriber import TranscriptSegment


def test_collect_batch_dir(tmp_path: Path) -> None:
    (tmp_path / "a.mp4").write_bytes(b"x")
    (tmp_path / "b.mov").write_bytes(b"x")
    (tmp_path / "note.txt").write_bytes(b"x")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "c.mp4").write_bytes(b"x")  # non-recursive
    found = collect_batch_videos(batch_dir=tmp_path)
    names = {p.name for p in found}
    assert names == {"a.mp4", "b.mov"}


def test_collect_batch_empty(tmp_path: Path) -> None:
    with pytest.raises(PipelineError, match="No videos"):
        collect_batch_videos(batch_dir=tmp_path)


def test_run_batch_mocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import config

    jobs = tmp_path / "jobs"
    out = tmp_path / "output"
    temp = tmp_path / "temp"
    jobs.mkdir()
    out.mkdir()
    temp.mkdir()
    monkeypatch.setattr(config, "JOBS_DIR", jobs)
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(config, "TEMP_DIR", temp)

    a = tmp_path / "a.mp4"
    b = tmp_path / "b.mp4"
    a.write_bytes(b"\x00\x00\x00\x18ftyp")
    b.write_bytes(b"\x00\x00\x00\x18ftyp")

    calls: list[str] = []

    def fake_resolve(source, download_dir=None):
        return Path(source)

    def fake_pipeline(video_path, **kwargs):
        calls.append(str(video_path))
        out_path = Path(kwargs["output_path"])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"mp4")
        return PipelineResult(
            job_id=f"job_{len(calls)}",
            video=Path(video_path),
            audio=tmp_path / "a.wav",
            transcript=tmp_path / "t.json",
            ass=tmp_path / "s.ass",
            srt=tmp_path / "s.srt",
            output=out_path,
            status_path=tmp_path / "status.json",
            segments=[TranscriptSegment(0, 1, "你好", translation="xin chào")],
        )

    with (
        patch("core.batch.resolve_to_local_video", side_effect=fake_resolve),
        patch("core.batch.run_pipeline", side_effect=fake_pipeline),
    ):
        result = run_batch([a, b], output_dir=out)

    assert result.ok_count == 2
    assert result.error_count == 0
    assert len(calls) == 2
    assert result.summary_path.is_file()
    payload = json.loads(result.summary_path.read_text(encoding="utf-8"))
    assert payload["ok_count"] == 2
    assert payload["items"][0]["status"] == "done"


def test_run_batch_records_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import config
    from core.errors import VideoInputError

    monkeypatch.setattr(config, "TEMP_DIR", tmp_path / "temp")
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "output")
    (tmp_path / "temp").mkdir()
    (tmp_path / "output").mkdir()

    bad = tmp_path / "missing.mp4"

    def boom(source, download_dir=None):
        raise VideoInputError("nope")

    with patch("core.batch.resolve_to_local_video", side_effect=boom):
        result = run_batch([bad])

    assert result.ok_count == 0
    assert result.error_count == 1
    assert "nope" in (result.items[0].error or "")
