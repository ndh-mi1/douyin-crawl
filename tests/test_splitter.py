"""Reels split: cut marks must land in silence, never inside a sentence."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.errors import FFmpegError
from core.splitter import (
    SplitError,
    aspect_filter,
    is_inside_speech,
    keyframe_times,
    needs_aspect_fix,
    plan_split_points,
    silence_marks,
    speech_spans,
    split_for_reels,
)
from core.transcriber import TranscriptSegment


def _talking(pattern: list[tuple[float, float]]) -> list[TranscriptSegment]:
    return [
        TranscriptSegment(start=s, end=e, text="话", translation="Lời thoại")
        for s, e in pattern
    ]


def _continuous_speech(total: float, cue: float = 4.0) -> list[TranscriptSegment]:
    """Back-to-back cues with no gap at all, the worst case for cutting."""
    pattern = []
    t = 0.0
    while t < total:
        pattern.append((t, min(total, t + cue)))
        t += cue
    return _talking(pattern)


def test_a_clip_under_the_ceiling_is_not_split_at_all() -> None:
    segments = _talking([(1.0, 5.0), (6.0, 40.0)])
    assert plan_split_points(88.0, segments, target_secs=85.0, max_secs=90.0) == []


def test_a_long_clip_is_split_into_parts_below_the_reels_ceiling() -> None:
    segments = _continuous_speech(240.0, cue=3.0)
    ranges = plan_split_points(240.0, segments, target_secs=85.0, max_secs=90.0)

    assert len(ranges) >= 3
    assert ranges[0][0] == 0.0
    assert ranges[-1][1] == pytest.approx(240.0)
    for start, end in ranges:
        assert 3.0 <= end - start <= 90.0
    for earlier, later in zip(ranges, ranges[1:]):
        assert earlier[1] == later[0]


def test_cut_points_never_land_in_the_middle_of_a_spoken_cue() -> None:
    """The whole point of using the transcript: no part starts mid-sentence."""
    # Cues run 8 s each with a 1.4 s pause between them, so a blind cut at
    # exactly 85 s would fall inside the cue spanning 84.6-92.6 s.
    pattern: list[tuple[float, float]] = []
    t = 0.0
    while t < 300.0:
        pattern.append((t, t + 8.0))
        t += 9.4
    segments = _talking(pattern)
    spans = speech_spans(segments)

    ranges = plan_split_points(300.0, segments, target_secs=85.0, max_secs=90.0)

    interior_cuts = [end for _, end in ranges[:-1]]
    assert interior_cuts, "expected at least one interior cut"
    for cut in interior_cuts:
        assert not is_inside_speech(cut, spans), f"cut at {cut}s slices a sentence"


def test_a_cut_is_pulled_back_to_the_nearest_pause_before_the_ceiling() -> None:
    segments = _talking([(0.0, 70.0), (72.0, 130.0), (132.0, 200.0)])
    ranges = plan_split_points(200.0, segments, target_secs=85.0, max_secs=90.0)

    # 85 s sits inside the 72-130 s cue; the only pause in reach is 70-72 s.
    assert ranges[0][1] == pytest.approx(71.0)


def test_non_stop_speech_still_respects_the_ninety_second_ceiling() -> None:
    """A single unbroken cue leaves no pause; the cap must still hold."""
    segments = _talking([(0.0, 200.0)])
    ranges = plan_split_points(200.0, segments, target_secs=85.0, max_secs=90.0)

    assert all(end - start <= 90.0 for start, end in ranges)


def test_the_last_part_is_never_shorter_than_reels_accepts() -> None:
    segments = _continuous_speech(91.0, cue=2.0)
    ranges = plan_split_points(91.0, segments, target_secs=85.0, max_secs=90.0)

    assert ranges[-1][1] - ranges[-1][0] >= 3.0


def test_back_to_back_cues_are_cut_on_a_sentence_boundary(tmp_path: Path) -> None:
    """Dubbed cues often touch; the boundary between them is still a safe cut."""
    segments = _talking([(0.0, 40.0), (40.0, 82.0), (82.0, 130.0)])
    cues = [(float(s.start), float(s.end)) for s in segments]

    ranges = plan_split_points(130.0, segments, target_secs=85.0, max_secs=90.0)

    cut = ranges[0][1]
    assert cut in {40.0, 82.0}
    assert not is_inside_speech(cut, cues)


def test_parts_come_out_evenly_sized_instead_of_leaving_a_stub() -> None:
    """A 94 s clip should become two halves, not 89 s plus an unpostable 5 s."""
    segments = _continuous_speech(94.0, cue=2.0)
    ranges = plan_split_points(94.0, segments, target_secs=85.0, max_secs=90.0)

    assert len(ranges) == 2
    lengths = [end - start for start, end in ranges]
    assert min(lengths) > 30.0
    assert max(lengths) - min(lengths) < 10.0


def test_silence_marks_sit_between_two_cues() -> None:
    spans = speech_spans(_talking([(0.0, 4.0), (6.0, 9.0)]))
    assert silence_marks(spans, 12.0)[0] == pytest.approx(5.0)


def test_overlapping_cues_merge_into_one_speech_span() -> None:
    spans = speech_spans(_talking([(0.0, 5.0), (3.0, 9.0), (12.0, 14.0)]))
    assert spans == [(0.0, 9.0), (12.0, 14.0)]


def test_a_vertical_clip_is_already_the_right_shape() -> None:
    assert needs_aspect_fix(720, 1280) is False
    assert needs_aspect_fix(1080, 1920) is False
    assert needs_aspect_fix(1280, 720) is True


def test_padding_keeps_the_whole_frame_while_crop_throws_sides_away() -> None:
    padded = aspect_filter("pad")
    assert "force_original_aspect_ratio=decrease" in padded
    assert "overlay=" in padded
    assert padded.endswith("[vout]")

    cropped = aspect_filter("crop")
    assert "crop=" in cropped
    assert "overlay=" not in cropped


def test_split_does_nothing_when_the_clip_already_fits_reels(tmp_path: Path) -> None:
    video = tmp_path / "short.mp4"
    video.write_bytes(b"mp4")

    with (
        patch("core.splitter.get_media_duration", return_value=60.0),
        patch("core.splitter.get_video_dimensions", return_value=(720, 1280)),
        patch("core.splitter.subprocess.run") as run_mock,
    ):
        parts = split_for_reels(video, tmp_path / "out", _talking([(1.0, 10.0)]))

    assert parts == []
    run_mock.assert_not_called()


def _write_output(cmd, **kwargs):
    Path(cmd[-1]).parent.mkdir(parents=True, exist_ok=True)
    Path(cmd[-1]).write_bytes(b"mp4data")
    return subprocess.CompletedProcess(cmd, 0, "", "")


def test_a_cut_on_a_keyframe_is_stream_copied_instead_of_re_encoded(
    tmp_path: Path,
) -> None:
    video = tmp_path / "long.mp4"
    video.write_bytes(b"mp4")

    with (
        patch("core.splitter.get_media_duration", return_value=170.0),
        patch("core.splitter.get_video_dimensions", return_value=(720, 1280)),
        patch("core.splitter.keyframe_times", return_value=[0.0, 85.0]),
        patch("core.splitter.require_ffmpeg", return_value="ffmpeg"),
        patch("core.splitter.subprocess.run", side_effect=_write_output) as run_mock,
    ):
        parts = split_for_reels(
            video, tmp_path / "out", _continuous_speech(170.0, cue=3.0)
        )

    assert len(parts) == 2
    first_cmd = run_mock.call_args_list[0].args[0]
    assert "-c" in first_cmd and "copy" in first_cmd
    assert parts[0].copied is True


def test_a_cut_away_from_a_keyframe_is_re_encoded_for_an_exact_start(
    tmp_path: Path,
) -> None:
    """Stream copy would snap the start back to the previous keyframe."""
    video = tmp_path / "long.mp4"
    video.write_bytes(b"mp4")

    with (
        patch("core.splitter.get_media_duration", return_value=170.0),
        patch("core.splitter.get_video_dimensions", return_value=(720, 1280)),
        patch("core.splitter.keyframe_times", return_value=[0.0]),
        patch("core.splitter.require_ffmpeg", return_value="ffmpeg"),
        patch("core.splitter.resolve_video_encoder", return_value="libx264"),
        patch("core.splitter.subprocess.run", side_effect=_write_output) as run_mock,
    ):
        parts = split_for_reels(
            video, tmp_path / "out", _continuous_speech(170.0, cue=3.0)
        )

    second_cmd = run_mock.call_args_list[1].args[0]
    assert "libx264" in second_cmd
    assert parts[1].copied is False
    assert run_mock.call_args_list[1].kwargs.get("shell") is False


def test_a_landscape_clip_is_padded_back_to_nine_by_sixteen(tmp_path: Path) -> None:
    video = tmp_path / "wide.mp4"
    video.write_bytes(b"mp4")

    with (
        patch("core.splitter.get_media_duration", return_value=40.0),
        patch("core.splitter.get_video_dimensions", return_value=(1280, 720)),
        patch("core.splitter.require_ffmpeg", return_value="ffmpeg"),
        patch("core.splitter.resolve_video_encoder", return_value="libx264"),
        patch("core.splitter.subprocess.run", side_effect=_write_output) as run_mock,
    ):
        parts = split_for_reels(video, tmp_path / "out", _talking([(1.0, 30.0)]))

    assert len(parts) == 1
    cmd = run_mock.call_args_list[0].args[0]
    assert "-filter_complex" in cmd
    assert "[vout]" in cmd
    assert "copy" not in cmd


def test_split_reports_a_clear_error_when_ffmpeg_fails(tmp_path: Path) -> None:
    video = tmp_path / "long.mp4"
    video.write_bytes(b"mp4")

    def _fail(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, "", "encoder exploded")

    with (
        patch("core.splitter.get_media_duration", return_value=170.0),
        patch("core.splitter.get_video_dimensions", return_value=(720, 1280)),
        patch("core.splitter.keyframe_times", return_value=[0.0]),
        patch("core.splitter.require_ffmpeg", return_value="ffmpeg"),
        patch("core.splitter.resolve_video_encoder", return_value="libx264"),
        patch("core.splitter.subprocess.run", side_effect=_fail),
    ):
        with pytest.raises(SplitError, match="part 1"):
            split_for_reels(video, tmp_path / "out", _continuous_speech(170.0))


def test_keyframe_probe_returns_no_marks_when_ffprobe_is_missing(
    tmp_path: Path,
) -> None:
    video = tmp_path / "x.mp4"
    video.write_bytes(b"mp4")
    with patch("core.splitter.find_ffprobe", side_effect=FFmpegError("no ffprobe")):
        with pytest.raises(FFmpegError):
            keyframe_times(video)


def test_keyframe_probe_reads_the_pts_times(tmp_path: Path) -> None:
    video = tmp_path / "x.mp4"
    video.write_bytes(b"mp4")
    payload = '{"frames": [{"pts_time": "8.5"}, {"pts_time": "0.0"}]}'
    proc = MagicMock(returncode=0, stdout=payload, stderr="")
    with (
        patch("core.splitter.find_ffprobe", return_value="ffprobe"),
        patch("core.splitter.subprocess.run", return_value=proc),
    ):
        assert keyframe_times(video) == [0.0, 8.5]
