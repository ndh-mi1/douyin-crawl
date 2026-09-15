"""
Cut a finished clip into Reels-sized parts (publish prep, after render).

Facebook Reels only accepts 3-90 seconds, so a longer clip cannot be posted at
all. The cut marks are chosen from the gaps between subtitle cues, which the
pipeline already knows exactly, so a part never starts or ends in the middle of
a spoken sentence.
"""

from __future__ import annotations

import json
import logging
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import config
from core.encoder_probe import encoder_quality_args, resolve_video_encoder
from core.errors import AppError
from core.ffmpeg_utils import (
    find_ffprobe,
    get_media_duration,
    get_video_dimensions,
    require_ffmpeg,
)
from core.transcriber import TranscriptSegment

logger = logging.getLogger(__name__)

SPLIT_TIMEOUT_S = 3600


class SplitError(AppError):
    """Reels split failure."""

    def __init__(self, reason: str, stage: str = "split") -> None:
        super().__init__(stage=stage, reason=reason)


@dataclass(frozen=True)
class SplitPart:
    """One produced part and how it was made."""

    index: int
    start: float
    end: float
    path: Path
    copied: bool

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


def cue_spans(segments: Sequence[TranscriptSegment]) -> list[tuple[float, float]]:
    """
    Sorted cue intervals, kept separate rather than merged.

    Two cues that touch (one sentence ending exactly where the next begins)
    still offer a legitimate cut point between them, which merging would hide.
    """
    return sorted(
        (float(s.start), float(s.end))
        for s in segments
        if float(s.end) > float(s.start)
    )


def speech_spans(segments: Sequence[TranscriptSegment]) -> list[tuple[float, float]]:
    """Merged, sorted intervals where somebody is speaking."""
    spans = cue_spans(segments)
    merged: list[tuple[float, float]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def is_inside_speech(time_s: float, spans: Sequence[tuple[float, float]]) -> bool:
    """
    True when cutting here would slice a sentence in half.

    A mark exactly on a cue edge is a sentence boundary, so the comparison is
    strict on both sides.
    """
    for start, end in spans:
        if start < float(time_s) < end:
            return True
    return False


def silence_marks(
    spans: Sequence[tuple[float, float]], duration: float
) -> list[float]:
    """Mid-points of every gap between spoken spans, plus the clip's own end."""
    marks: list[float] = []
    for index in range(len(spans) - 1):
        gap_start = spans[index][1]
        gap_end = spans[index + 1][0]
        if gap_end > gap_start:
            marks.append((gap_start + gap_end) / 2.0)
    if spans:
        tail = spans[-1][1]
        if duration > tail:
            marks.append((tail + duration) / 2.0)
    return marks


def choose_cut(
    ideal: float,
    low: float,
    high: float,
    *,
    cues: Sequence[tuple[float, float]],
    marks: Sequence[float],
) -> float:
    """
    Best cut mark inside ``[low, high]``, preferring a real pause.

    Order of preference: the middle of a silence between two cues, then the
    boundary where one cue ends and the next begins, and only if the clip talks
    without a single break in that whole window, the ideal mark itself.
    """
    if high < low:
        low, high = high, low

    pauses = [m for m in marks if low <= m <= high and not is_inside_speech(m, cues)]
    if pauses:
        return min(pauses, key=lambda m: abs(m - ideal))

    boundaries = [
        edge
        for span in cues
        for edge in span
        if low <= edge <= high and not is_inside_speech(edge, cues)
    ]
    if boundaries:
        return min(boundaries, key=lambda m: abs(m - ideal))

    logger.warning(
        "No pause between %.2fs and %.2fs; cutting inside continuous speech.", low, high
    )
    return min(max(ideal, low), high)


def plan_split_points(
    duration: float,
    segments: Sequence[TranscriptSegment],
    *,
    target_secs: float | None = None,
    max_secs: float | None = None,
    min_secs: float | None = None,
    search_window: float | None = None,
) -> list[tuple[float, float]]:
    """
    Plan ``(start, end)`` ranges no longer than ``max_secs``.

    Returns an empty list when the clip already fits, which is the signal to
    leave the file completely alone rather than re-encode it for nothing.

    Parts are of roughly equal length rather than "as long as allowed, then a
    stub": a 94 s clip becomes two parts of about 47 s, not 89 s plus 5 s, and
    every interior cut is moved onto a pause or a sentence boundary.
    """
    total = float(duration)
    ceiling = float(config.SPLIT_MAX_SECS if max_secs is None else max_secs)
    aim = float(config.SPLIT_TARGET_SECS if target_secs is None else target_secs)
    floor = float(config.SPLIT_MIN_SECS if min_secs is None else min_secs)
    window = float(
        config.SPLIT_SEARCH_WINDOW_SECS if search_window is None else search_window
    )
    aim = max(floor, min(aim, ceiling))

    if total <= ceiling:
        return []

    count = max(2, -(-int(total * 1000) // int(aim * 1000)))
    # Never plan more parts than can each hold the Reels minimum.
    count = min(count, max(2, int(total // floor)))
    even = total / count

    cues = cue_spans(segments)
    marks = silence_marks(speech_spans(segments), total)

    cuts: list[float] = []
    previous = 0.0
    for index in range(1, count):
        remaining_parts = count - index
        ideal = even * index
        low = max(previous + floor, ideal - window, total - ceiling * remaining_parts)
        high = min(previous + ceiling, ideal + window, total - floor * remaining_parts)
        cut = choose_cut(ideal, low, high, cues=cues, marks=marks)
        cuts.append(cut)
        previous = cut

    bounds = [0.0, *cuts, total]
    return [
        (round(bounds[i], 3), round(bounds[i + 1], 3)) for i in range(len(bounds) - 1)
    ]


def keyframe_times(video: str | Path, *, limit: int = 4000) -> list[float]:
    """Timestamps of the video keyframes, used to decide copy vs re-encode."""
    source = Path(video).expanduser()
    cmd = [
        find_ffprobe(),
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-skip_frame",
        "nokey",
        "-show_entries",
        "frame=pts_time",
        "-of",
        "json",
        str(source.resolve()),
    ]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=300, shell=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("Keyframe probe failed (%s); parts will be re-encoded.", exc)
        return []
    if proc.returncode != 0:
        return []
    try:
        frames = json.loads(proc.stdout or "{}").get("frames") or []
    except json.JSONDecodeError:
        return []
    times: list[float] = []
    for frame in frames[:limit]:
        raw = frame.get("pts_time")
        if raw is None:
            continue
        try:
            times.append(float(raw))
        except (TypeError, ValueError):
            continue
    return sorted(times)


def needs_aspect_fix(
    width: int, height: int, *, target_w: int | None = None, target_h: int | None = None
) -> bool:
    """True when the frame is not close enough to the wanted 9:16 shape."""
    want_w = int(config.SPLIT_TARGET_WIDTH if target_w is None else target_w)
    want_h = int(config.SPLIT_TARGET_HEIGHT if target_h is None else target_h)
    if width <= 0 or height <= 0:
        return False
    wanted = want_w / want_h
    actual = width / height
    return abs(actual - wanted) > 0.01


def aspect_filter(mode: str | None = None) -> str:
    """
    FFmpeg filter turning any frame into the target 9:16 canvas.

    ``pad`` is the default: cropping a landscape clip to 9:16 throws away most
    of the picture and would cut into the Vietnamese subtitles we burned across
    the bottom. The padding is a blurred, scaled copy of the frame itself, which
    reads far better than black bars.
    """
    want_w = int(config.SPLIT_TARGET_WIDTH)
    want_h = int(config.SPLIT_TARGET_HEIGHT)
    chosen = str(config.SPLIT_ASPECT_MODE if mode is None else mode).strip().lower()
    if chosen == "crop":
        return (
            f"[0:v]scale={want_w}:{want_h}:force_original_aspect_ratio=increase,"
            f"crop={want_w}:{want_h},setsar=1[vout]"
        )
    return (
        f"[0:v]split=2[bg][fg];"
        f"[bg]scale={want_w}:{want_h}:force_original_aspect_ratio=increase,"
        f"crop={want_w}:{want_h},boxblur=24:2[bgb];"
        f"[fg]scale={want_w}:{want_h}:force_original_aspect_ratio=decrease[fgs];"
        f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1[vout]"
    )


def _cut_command(
    video: Path,
    destination: Path,
    start: float,
    end: float,
    *,
    copy_streams: bool,
    aspect_mode: str | None,
) -> list[str]:
    cmd = [
        require_ffmpeg(),
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{start:.3f}",
        # A duration, not an absolute mark: whether "-to" counts from the file
        # start or from the seek point has changed between FFmpeg releases.
        "-t",
        f"{max(0.001, end - start):.3f}",
        "-i",
        str(video.resolve()),
    ]
    if copy_streams:
        cmd.extend(["-c", "copy"])
    else:
        encoder = resolve_video_encoder()
        if aspect_mode is not None:
            cmd.extend(
                [
                    "-filter_complex",
                    aspect_filter(aspect_mode),
                    "-map",
                    "[vout]",
                    "-map",
                    "0:a?",
                ]
            )
        cmd.extend(
            [
                "-c:v",
                encoder,
                *encoder_quality_args(encoder, int(config.OUTPUT_CRF)),
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                config.OUTPUT_AUDIO_CODEC,
                "-b:a",
                config.OUTPUT_AUDIO_BITRATE,
            ]
        )
    cmd.extend(["-movflags", "+faststart", "-y", str(destination.resolve())])
    return cmd


def split_for_reels(
    video: str | Path,
    out_dir: str | Path,
    segments: Sequence[TranscriptSegment],
    *,
    target_secs: float | None = None,
    max_secs: float | None = None,
    aspect_mode: str | None = None,
) -> list[SplitPart]:
    """
    Write Reels-sized parts of ``video`` into ``out_dir``.

    Returns an empty list when the clip already fits the 90 s ceiling and the
    frame is already 9:16, in which case nothing is written and nothing is
    re-encoded.
    """
    source = Path(video).expanduser()
    if not source.is_file():
        raise SplitError(f"Video file not found for split: {source}")

    try:
        duration = get_media_duration(source)
    except AppError as exc:
        raise SplitError(f"Could not measure the clip before splitting: {exc}") from exc

    try:
        width, height = get_video_dimensions(source)
    except AppError:
        width, height = 0, 0
    fix_aspect = needs_aspect_fix(width, height)

    ranges = plan_split_points(
        duration, segments, target_secs=target_secs, max_secs=max_secs
    )
    if not ranges and not fix_aspect:
        logger.info("Clip already fits Reels (%.1fs, %sx%s); nothing to do.", duration, width, height)
        return []
    if not ranges:
        ranges = [(0.0, round(duration, 3))]

    keys = set() if fix_aspect else {round(t, 2) for t in keyframe_times(source)}
    destination_dir = Path(out_dir).expanduser()
    destination_dir.mkdir(parents=True, exist_ok=True)

    parts: list[SplitPart] = []
    for index, (start, end) in enumerate(ranges, start=1):
        out_path = destination_dir / f"part{index:02d}.mp4"
        if out_path.exists():
            out_path.unlink()
        # Stream copy is exact and free, but only when the cut lands on a
        # keyframe; anywhere else FFmpeg would silently snap the start back to
        # the previous one, which on these clips is up to 8.5 s away.
        copy_streams = not fix_aspect and round(start, 2) in keys
        cmd = _cut_command(
            source,
            out_path,
            start,
            end,
            copy_streams=copy_streams,
            aspect_mode=(aspect_mode or config.SPLIT_ASPECT_MODE) if fix_aspect else None,
        )
        logger.info("Splitting part %s: %.2fs-%.2fs (%s)", index, start, end, "copy" if copy_streams else "encode")
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=SPLIT_TIMEOUT_S, shell=False
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SplitError(f"FFmpeg failed while cutting part {index}: {exc}") from exc
        if proc.returncode != 0 or not out_path.is_file() or out_path.stat().st_size <= 0:
            detail = (proc.stderr or proc.stdout or "").strip()[-300:]
            raise SplitError(
                f"FFmpeg could not write part {index} ({start:.2f}-{end:.2f}s). {detail}"
            )
        parts.append(
            SplitPart(
                index=index,
                start=float(start),
                end=float(end),
                path=out_path.resolve(),
                copied=copy_streams,
            )
        )

    logger.info("Wrote %s Reels parts into %s", len(parts), destination_dir)
    return parts
