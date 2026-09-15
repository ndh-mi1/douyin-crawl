"""Unit tests for job dirs / status JSON / pipeline orchestration."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.errors import PipelineError
from core.pipeline import (
    JobStatus,
    continue_pipeline,
    create_job_paths,
    make_job_id,
    read_status,
    run_pipeline,
    write_status,
)
from core.transcriber import TranscriptSegment
from core.tts import DubTrackResult


@pytest.fixture(autouse=True)
def _disable_gemini_for_pipeline_tests(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pipeline unit tests mock MT/TTS; skip live Gemini calls."""
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setattr("config.GEMINI_API_KEY", "")
    monkeypatch.setattr("config.GEMINI_POLISH_ENABLED", False)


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

    def fake_extract(src, dest, **_kw):
        Path(dest).write_bytes(b"RIFF")
        return Path(dest).resolve()

    def fake_transcribe(*_a, **_k):
        return [TranscriptSegment(0.0, 1.0, "你好")]

    def fake_translate(segs):
        return segments

    def fake_subs(segs, ass, srt, **_kw):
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


def test_gemini_failure_falls_back_to_the_plain_translation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A Gemini outage must not fail the job — it only skips the polish step."""
    from core.errors import TranslationError

    monkeypatch.setattr("config.GEMINI_API_KEY", "test-key")
    monkeypatch.setattr("config.GEMINI_POLISH_ENABLED", True)

    video = tmp_path / "sample.mp4"
    video.write_bytes(b"fake")
    jobs = tmp_path / "jobs"
    out = tmp_path / "out" / "final.mp4"

    def fake_extract(src, dest, **_kw):
        Path(dest).write_bytes(b"RIFF")
        return Path(dest).resolve()

    def fake_subs(segs, ass, srt, **_kw):
        Path(ass).write_text("ASS", encoding="utf-8")
        Path(srt).write_text("SRT", encoding="utf-8")
        return Path(ass).resolve(), Path(srt).resolve()

    def fake_render(video_path, ass, output, **kwargs):
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_bytes(b"mp4")
        return Path(output).resolve()

    with (
        patch("core.pipeline.validate_video_input", side_effect=lambda p, **k: Path(p).resolve()),
        patch("core.pipeline.require_ffmpeg", return_value="ffmpeg"),
        patch("core.pipeline.extract_audio", side_effect=fake_extract),
        patch(
            "core.pipeline.transcribe_audio",
            side_effect=lambda *a, **k: [TranscriptSegment(0.0, 1.0, "你好")],
        ),
        patch(
            "core.pipeline.translate_segments",
            side_effect=lambda segs: [
                TranscriptSegment(0.0, 1.0, "你好", translation="xin chào")
            ],
        ),
        patch(
            "core.translator_gemini.polish_segments_gemini",
            side_effect=TranslationError("Gemini API returned 503", stage="gemini"),
        ),
        patch("core.pipeline.generate_subtitles", side_effect=fake_subs),
        patch("core.pipeline.render_subtitle", side_effect=fake_render),
        patch("core.pipeline.config.OUTPUT_DIR", tmp_path / "output"),
        patch("core.pipeline.config.JOBS_DIR", jobs),
    ):
        result = run_pipeline(
            video, output_path=out, job_id="geminifail", jobs_dir=jobs, dub=False
        )

    status = read_status(result.status_path)
    assert status.status == "done"
    assert "503" in status.artifacts.get("gemini_warning", "")


def test_music_only_clip_ships_the_source_video(tmp_path: Path) -> None:
    """No real speech: publish the clip, do not invent subtitles or a dub."""
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"SOURCE-MP4")
    jobs = tmp_path / "jobs"
    out = tmp_path / "out" / "final.mp4"

    def fake_extract(src, dest, **_kw):
        Path(dest).write_bytes(b"RIFF")
        return Path(dest).resolve()

    translated = MagicMock()
    subs = MagicMock()
    render = MagicMock()

    with (
        patch("core.pipeline.validate_video_input", side_effect=lambda p, **k: Path(p).resolve()),
        patch("core.pipeline.require_ffmpeg", return_value="ffmpeg"),
        patch("core.pipeline.extract_audio", side_effect=fake_extract),
        # Whisper only produced subtitle-credit filler over the music.
        patch(
            "core.pipeline.transcribe_audio",
            return_value=[TranscriptSegment(0.0, 2.0, "中文字幕小组")],
        ),
        patch("core.pipeline.translate_segments", translated),
        patch("core.pipeline.generate_subtitles", subs),
        patch("core.pipeline.render_subtitle", render),
        patch("core.pipeline.config.OUTPUT_DIR", tmp_path / "output"),
        patch("core.pipeline.config.JOBS_DIR", jobs),
    ):
        result = run_pipeline(
            video, output_path=out, job_id="silentjob", jobs_dir=jobs, dub=True
        )

    translated.assert_not_called()
    subs.assert_not_called()
    render.assert_not_called()
    assert result.output.read_bytes() == b"SOURCE-MP4"
    assert result.segments == []
    assert result.ass is None
    status = read_status(result.status_path)
    assert status.status == "done"
    assert status.artifacts.get("no_speech") == "true"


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


def test_run_pipeline_pause_and_continue(tmp_path: Path) -> None:
    video = tmp_path / "sample.mp4"
    video.write_bytes(b"fake")
    jobs = tmp_path / "jobs"
    out = tmp_path / "out" / "final.mp4"

    segments_src = [TranscriptSegment(0.0, 1.0, "你好")]
    translated = [
        TranscriptSegment(0.0, 1.0, "你好", translation="xin chào"),
    ]

    def fake_validate(path, check_ffmpeg=True):
        return Path(path).resolve()

    def fake_extract(src, dest, **_kw):
        Path(dest).write_bytes(b"RIFF")
        return Path(dest).resolve()

    def fake_transcribe(*_a, **_k):
        return segments_src

    def fake_translate(segs):
        return translated

    def fake_subs(segs, ass, srt, **_kw):
        Path(ass).write_text("ASS", encoding="utf-8")
        Path(srt).write_text("SRT", encoding="utf-8")
        return Path(ass).resolve(), Path(srt).resolve()

    def fake_render(video_path, ass, output, **kwargs):
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_bytes(b"mp4")
        return Path(output).resolve()

    def fake_dub(segs, dest, **kwargs):
        Path(dest).write_bytes(b"RIFF")
        timed = [
            TranscriptSegment(
                0.0,
                0.8,
                segs[0].text,
                translation=segs[0].translation,
            )
        ]
        return DubTrackResult(path=Path(dest).resolve(), timed_segments=timed)

    with (
        patch("core.pipeline.validate_video_input", side_effect=fake_validate),
        patch("core.pipeline.require_ffmpeg", return_value="ffmpeg"),
        patch("core.pipeline.extract_audio", side_effect=fake_extract),
        patch("core.pipeline.transcribe_audio", side_effect=fake_transcribe),
        patch("core.pipeline.translate_segments", side_effect=fake_translate),
        patch("core.pipeline.generate_subtitles", side_effect=fake_subs),
        patch("core.pipeline.render_subtitle", side_effect=fake_render),
        patch("core.pipeline.build_dub_track", side_effect=fake_dub),
        patch("core.pipeline.config.OUTPUT_DIR", tmp_path / "output"),
        patch("core.pipeline.config.JOBS_DIR", jobs),
    ):
        paused = run_pipeline(
            video,
            dub=True,
            keep_music=False,
            replace_audio=True,
            output_path=out,
            job_id="reviewjob",
            jobs_dir=jobs,
            pause_for_review=True,
        )
        assert paused.waiting_review is True
        status = read_status(paused.status_path)
        assert status.status == "waiting_review"
        assert status.stage == "review"
        assert (jobs / "reviewjob" / "transcript.json").is_file()

        edited = [
            TranscriptSegment(0.0, 1.0, "你好", translation="chào bạn đã sửa"),
        ]
        result = continue_pipeline(
            "reviewjob",
            segments=edited,
            jobs_dir=jobs,
        )

    assert result.waiting_review is False
    assert result.output == out.resolve()
    final = read_status(result.status_path)
    assert final.status == "done"
    assert final.progress == 100.0
    raw = json.loads((jobs / "reviewjob" / "transcript.json").read_text(encoding="utf-8"))
    assert raw[0]["translation"] == "chào bạn đã sửa"


def test_keep_music_falls_back_to_duck_when_demucs_fails(tmp_path: Path) -> None:
    from core.errors import SeparationError
    from core.tts import DubTrackResult

    video = tmp_path / "sample.mp4"
    video.write_bytes(b"fake")
    jobs = tmp_path / "jobs"
    out = tmp_path / "out" / "final.mp4"
    translated = [TranscriptSegment(0.0, 1.0, "你好", translation="xin chào")]

    def fake_validate(path, check_ffmpeg=True):
        return Path(path).resolve()

    def fake_extract(src, dest, **_kw):
        Path(dest).write_bytes(b"RIFF")
        return Path(dest).resolve()

    def fake_transcribe(audio, **kwargs):
        return [TranscriptSegment(0.0, 1.0, "你好")]

    def fake_translate(segs, **kwargs):
        return translated

    def fake_subs(segs, ass, srt, **_kw):
        Path(ass).write_text("ASS", encoding="utf-8")
        Path(srt).write_text("SRT", encoding="utf-8")
        return Path(ass).resolve(), Path(srt).resolve()

    def fake_render(video_path, ass, output, **kwargs):
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_bytes(b"mp4")
        return Path(output).resolve()

    def fake_dub(segs, dest, **kwargs):
        Path(dest).write_bytes(b"RIFF")
        return DubTrackResult(
            path=Path(dest).resolve(),
            timed_segments=list(segs),
        )

    with (
        patch("core.pipeline.validate_video_input", side_effect=fake_validate),
        patch("core.pipeline.require_ffmpeg", return_value="ffmpeg"),
        patch("core.pipeline.extract_audio", side_effect=fake_extract),
        patch("core.pipeline.transcribe_audio", side_effect=fake_transcribe),
        patch("core.pipeline.translate_segments", side_effect=fake_translate),
        patch("core.pipeline.generate_subtitles", side_effect=fake_subs),
        patch("core.pipeline.render_subtitle", side_effect=fake_render),
        patch("core.pipeline.build_dub_track", side_effect=fake_dub),
        patch(
            "core.pipeline.separate_instrumental",
            side_effect=SeparationError("lameenc blocked"),
        ),
        patch("core.pipeline.config.OUTPUT_DIR", tmp_path / "output"),
        patch("core.pipeline.config.JOBS_DIR", jobs),
    ):
        result = run_pipeline(
            video,
            dub=True,
            keep_music=True,
            output_path=out,
            job_id="demucsfail",
            jobs_dir=jobs,
            pause_for_review=False,
        )

    assert result.output == out.resolve()
    status = read_status(result.status_path)
    assert status.status == "done"
    assert status.artifacts.get("demucs_fallback") == "duck"


def test_demucs_gets_full_bandwidth_audio_not_the_asr_track(tmp_path: Path) -> None:
    """Separating the 16 kHz ASR track leaves a muffled, buzzy music bed."""
    from core.tts import DubTrackResult

    video = tmp_path / "sample.mp4"
    video.write_bytes(b"fake")
    jobs = tmp_path / "jobs"
    out = tmp_path / "out" / "final.mp4"
    translated = [TranscriptSegment(0.0, 1.0, "你好", translation="xin chào")]
    extract_calls: list[tuple[str, int | None, int | None]] = []
    separated_from: list[str] = []

    def fake_extract(src, dest, *, sample_rate=None, channels=None):
        Path(dest).write_bytes(b"RIFF")
        extract_calls.append((Path(dest).name, sample_rate, channels))
        return Path(dest).resolve()

    def fake_separate(source, destination, **kwargs):
        separated_from.append(Path(source).name)
        Path(destination).write_bytes(b"RIFF")
        return Path(destination).resolve()

    def fake_mix(bed, dub_path, dest, **kwargs):
        Path(dest).write_bytes(b"RIFF")
        return Path(dest).resolve()

    def fake_dub(segs, dest, **kwargs):
        Path(dest).write_bytes(b"RIFF")
        return DubTrackResult(path=Path(dest).resolve(), timed_segments=list(segs))

    def fake_subs(segs, ass, srt, **_kw):
        Path(ass).write_text("ASS", encoding="utf-8")
        Path(srt).write_text("SRT", encoding="utf-8")
        return Path(ass).resolve(), Path(srt).resolve()

    def fake_render(video_path, ass, output, **kwargs):
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_bytes(b"mp4")
        return Path(output).resolve()

    with (
        patch(
            "core.pipeline.validate_video_input",
            side_effect=lambda p, check_ffmpeg=True: Path(p).resolve(),
        ),
        patch("core.pipeline.require_ffmpeg", return_value="ffmpeg"),
        patch("core.pipeline.extract_audio", side_effect=fake_extract),
        patch(
            "core.pipeline.transcribe_audio",
            side_effect=lambda a, **k: [TranscriptSegment(0.0, 1.0, "你好")],
        ),
        patch(
            "core.pipeline.translate_segments", side_effect=lambda s, **k: translated
        ),
        patch("core.pipeline.generate_subtitles", side_effect=fake_subs),
        patch("core.pipeline.render_subtitle", side_effect=fake_render),
        patch("core.pipeline.build_dub_track", side_effect=fake_dub),
        patch("core.pipeline.separate_instrumental", side_effect=fake_separate),
        patch("core.pipeline.mix_dub_audio", side_effect=fake_mix),
        patch("core.pipeline.config.OUTPUT_DIR", tmp_path / "output"),
        patch("core.pipeline.config.JOBS_DIR", jobs),
    ):
        run_pipeline(
            video,
            dub=True,
            keep_music=True,
            output_path=out,
            job_id="hqbed",
            jobs_dir=jobs,
            pause_for_review=False,
        )

    assert separated_from == ["audio_hq.wav"]
    hq = [c for c in extract_calls if c[0] == "audio_hq.wav"]
    assert hq and hq[0][1] == 44100 and hq[0][2] == 2
