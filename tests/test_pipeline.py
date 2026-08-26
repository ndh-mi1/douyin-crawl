"""Unit tests for job dirs / status JSON / pipeline orchestration."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from core.errors import PipelineError
from core.pipeline import (
    JobStatus,
    create_job_paths,
    make_job_id,
    read_status,
    run_pipeline,
    write_status,
)
from core.transcriber import TranscriptSegment


def test_make_job_id_sanitizes_stem() -> None:
    jid = make_job_id("my video!!")
    assert " " not in jid
    assert "!" not in jid
    assert "my_video" in jid


def test_create_job_paths_writes_under_jobs_dir(tmp_path: Path) -> None:
    jobs = tmp_path / "jobs"
    paths = create_job_paths("clip", job_id="job1", jobs_dir=jobs)
    assert paths.root == (jobs / "job1").resolve()
    assert paths.root.is_dir()
    assert paths.status_path.name == "status.json"
    assert paths.audio.name == "audio.wav"


def test_create_job_paths_rejects_nonempty(tmp_path: Path) -> None:
    jobs = tmp_path / "jobs"
    create_job_paths("clip", job_id="job1", jobs_dir=jobs)
    (jobs / "job1" / "marker.txt").write_text("x", encoding="utf-8")
    with pytest.raises(PipelineError, match="not empty"):
        create_job_paths("clip", job_id="job1", jobs_dir=jobs)


def test_write_and_read_status(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    status = JobStatus(job_id="abc", status="running", stage="audio", input="in.mp4")
    write_status(path, status)
    loaded = read_status(path)
    assert loaded.job_id == "abc"
    assert loaded.status == "running"
    assert loaded.stage == "audio"
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["job_id"] == "abc"


def test_run_pipeline_mocked_success(tmp_path: Path) -> None:
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"fake")
    jobs = tmp_path / "jobs"
    out = tmp_path / "out" / "final.mp4"
    progress_labels: list[str] = []

    segments = [
        TranscriptSegment(0.0, 1.0, "你好", translation="xin chào"),
    ]

    def fake_validate(path, check_ffmpeg=True):
        return Path(path).resolve()

    def fake_extract(src, dest):
        Path(dest).write_bytes(b"RIFF")
        return Path(dest).resolve()

    def fake_transcribe(*_a, **_k):
        return [TranscriptSegment(0.0, 1.0, "你好")]

    def fake_translate(segs):
        return segments

    def fake_subs(segs, ass, srt):
        Path(ass).write_text("ASS", encoding="utf-8")
        Path(srt).write_text("SRT", encoding="utf-8")
        return Path(ass).resolve(), Path(srt).resolve()

    def fake_render(video_path, ass, output, **kwargs):
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_bytes(b"mp4")
        return Path(output).resolve()

    with (
        patch("core.pipeline.validate_video_input", side_effect=fake_validate),
        patch("core.pipeline.require_ffmpeg", return_value="ffmpeg"),
        patch("core.pipeline.extract_audio", side_effect=fake_extract),
        patch("core.pipeline.transcribe_audio", side_effect=fake_transcribe),
        patch("core.pipeline.translate_segments", side_effect=fake_translate),
        patch("core.pipeline.generate_subtitles", side_effect=fake_subs),
        patch("core.pipeline.render_subtitle", side_effect=fake_render),
        patch("core.pipeline.config.OUTPUT_DIR", tmp_path / "output"),
        patch("core.pipeline.config.JOBS_DIR", jobs),
    ):
        result = run_pipeline(
            video,
            output_path=out,
            job_id="testjob",
            jobs_dir=jobs,
            progress=progress_labels.append,
        )

    assert result.output == out.resolve()
    assert result.job_id == "testjob"
    assert result.status_path.is_file()
    status = read_status(result.status_path)
    assert status.status == "done"
    assert status.output == str(out.resolve())
    assert "Validating input..." in progress_labels
    assert "Rendering final video..." in progress_labels
    assert (jobs / "testjob" / "audio.wav").is_file()
    assert (jobs / "testjob" / "transcript.json").is_file()


def test_run_pipeline_records_error(tmp_path: Path) -> None:
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"fake")
    jobs = tmp_path / "jobs"

    with (
        patch(
            "core.pipeline.validate_video_input",
            return_value=video.resolve(),
        ),
        patch("core.pipeline.require_ffmpeg", return_value="ffmpeg"),
        patch(
            "core.pipeline.extract_audio",
            side_effect=PipelineError("boom", stage="audio"),
        ),
        patch("core.pipeline.config.JOBS_DIR", jobs),
        patch("core.pipeline.config.OUTPUT_DIR", tmp_path / "output"),
    ):
        with pytest.raises(PipelineError, match="boom"):
            run_pipeline(video, job_id="errjob", jobs_dir=jobs)

    status = read_status(jobs / "errjob" / "status.json")
    assert status.status == "error"
    assert "boom" in (status.error or "")


def test_run_pipeline_replace_requires_dub() -> None:
    with pytest.raises(PipelineError, match="requires dub"):
        run_pipeline("x.mp4", dub=False, replace_audio=True)
