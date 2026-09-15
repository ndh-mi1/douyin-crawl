"""
Cover image for a finished clip (publish prep, after render).

Facebook shows a poster frame before a Reel plays, and the frame at second 0 of
a Douyin clip is usually a fade-in or a title card. This module samples several
frames, keeps the brightest and most detailed one, then writes the Vietnamese
title over it in a font that really carries the diacritics.
"""

from __future__ import annotations

import logging
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

import config
from core.errors import AppError
from core.ffmpeg_utils import get_media_duration, require_ffmpeg
from core.transcriber import TranscriptSegment

logger = logging.getLogger(__name__)

FRAME_TIMEOUT_S = 60


class ThumbnailError(AppError):
    """Cover image could not be produced."""

    def __init__(self, reason: str, stage: str = "thumbnail") -> None:
        super().__init__(stage=stage, reason=reason)


@dataclass(frozen=True)
class FrameScore:
    """How usable one candidate frame looks as a cover."""

    time_s: float
    brightness: float
    detail: float

    @property
    def score(self) -> float:
        """
        Detail dominates, brightness only rescues a frame from being unreadable.

        A near-black fade-in has almost no spread of luminance, so the standard
        deviation alone already rejects it; the brightness term then breaks ties
        between two equally busy frames in favour of the lighter one.
        """
        if self.brightness < 24.0:
            return 0.0
        return self.detail + min(self.brightness, 160.0) * 0.15


def candidate_times(duration: float, count: int, edge_skip: float) -> list[float]:
    """Evenly spread sample marks that avoid the fade at either end."""
    total = max(0.0, float(duration))
    if total <= 0.0:
        return [0.0]
    n = max(1, int(count))
    skip = max(0.0, min(0.35, float(edge_skip)))
    first = total * skip
    last = total * (1.0 - skip)
    if last <= first:
        return [total / 2.0]
    if n == 1:
        return [(first + last) / 2.0]
    step = (last - first) / (n - 1)
    return [round(first + step * i, 3) for i in range(n)]


def strip_hashtags(text: str) -> str:
    """
    Drop the trailing hashtag block Douyin titles carry.

    Translating them produces noise like "# Khoa học đại chúng # Kế hoạch chọn"
    across the cover, which says nothing about the video.
    """
    import re

    cleaned = re.sub(r"[#＃][^\s#＃]+", " ", str(text or ""))
    return re.sub(r"\s+", " ", cleaned).strip(" -–—|,.·")


def resolve_title(
    source_title: str | None,
    segments: Sequence[TranscriptSegment],
    *,
    translate: Callable[[str], str] | None = None,
    max_chars: int = 90,
) -> str:
    """
    Best Vietnamese title available for the cover.

    The Douyin title is the hook the original creator wrote, so it is preferred
    once translated. When there is no title, or translation fails, the first
    spoken Vietnamese line is the next most representative text we hold.
    """
    raw = strip_hashtags(source_title)
    if raw and translate is not None:
        try:
            translated = str(translate(raw) or "").strip()
        except Exception as exc:  # noqa: BLE001
            logger.warning("Cover title translation failed (%s); using a cue.", exc)
            translated = ""
        if translated:
            return translated[:max_chars].strip()

    for seg in segments:
        line = str(getattr(seg, "translation", "") or "").strip()
        if line:
            return line[:max_chars].strip()

    return raw[:max_chars].strip()


def _extract_frame(video: Path, time_s: float, destination: Path) -> Path | None:
    cmd = [
        require_ffmpeg(),
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{max(0.0, float(time_s)):.3f}",
        "-i",
        str(video.resolve()),
        "-frames:v",
        "1",
        "-q:v",
        "2",
        "-y",
        str(destination),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=FRAME_TIMEOUT_S,
            shell=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("Frame grab at %.2fs failed: %s", time_s, exc)
        return None
    if proc.returncode != 0 or not destination.is_file() or destination.stat().st_size <= 0:
        return None
    return destination


def score_frame_file(path: Path) -> FrameScore:
    """Brightness mean and luminance spread of one extracted frame."""
    from PIL import Image, ImageStat

    with Image.open(path) as img:
        grey = img.convert("L")
        # Full-resolution statistics add nothing here and cost real time.
        grey.thumbnail((320, 320))
        stat = ImageStat.Stat(grey)
    return FrameScore(time_s=0.0, brightness=float(stat.mean[0]), detail=float(stat.stddev[0]))


def pick_cover_frame(
    video: str | Path,
    destination: str | Path,
    *,
    candidates: int | None = None,
    edge_skip: float | None = None,
) -> float:
    """
    Write the best-looking frame to ``destination`` and return its timestamp.

    Raises ``ThumbnailError`` when FFmpeg cannot produce a single frame.
    """
    source = Path(video).expanduser()
    target = Path(destination).expanduser()
    if not source.is_file():
        raise ThumbnailError(f"Video file not found for cover frame: {source}")

    try:
        duration = get_media_duration(source)
    except AppError as exc:
        logger.warning("Cover duration probe failed (%s); sampling near the start.", exc)
        duration = 0.0

    marks = candidate_times(
        duration,
        config.THUMBNAIL_CANDIDATES if candidates is None else candidates,
        config.THUMBNAIL_EDGE_SKIP if edge_skip is None else edge_skip,
    )

    target.parent.mkdir(parents=True, exist_ok=True)
    best_time: float | None = None
    best_score = -1.0
    with tempfile.TemporaryDirectory(prefix="cover_") as tmp:
        tmp_dir = Path(tmp)
        for index, mark in enumerate(marks):
            frame = _extract_frame(source, mark, tmp_dir / f"cand{index:02d}.jpg")
            if frame is None:
                continue
            try:
                measured = score_frame_file(frame)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Could not score frame at %.2fs: %s", mark, exc)
                continue
            value = FrameScore(mark, measured.brightness, measured.detail).score
            logger.debug("Cover candidate %.2fs score=%.2f", mark, value)
            if value > best_score:
                best_score = value
                best_time = mark
                target.write_bytes(frame.read_bytes())

    if best_time is None or not target.is_file():
        raise ThumbnailError(f"FFmpeg produced no usable cover frame for {source}")
    logger.info("Cover frame chosen at %.2fs (score %.2f)", best_time, best_score)
    return float(best_time)


def _windows_font_dirs() -> list[Path]:
    import os

    dirs = [Path(os.environ.get("SystemRoot", "C:/Windows")) / "Fonts"]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        dirs.append(Path(local) / "Microsoft" / "Windows" / "Fonts")
    return [d for d in dirs if d.is_dir()]


def font_renders_vietnamese(font) -> bool:
    """
    True when the font really draws Vietnamese diacritics instead of tofu.

    A missing glyph is drawn as the font's ``.notdef`` box, which is exactly
    what an unassigned private-use codepoint renders as. Comparing the two
    bitmaps therefore catches the empty-square failure the eye would catch.
    """
    notdef = font.getmask("\uf8ff", mode="L")
    for probe in ("ế", "ữ", "ạ", "Đ"):
        mask = font.getmask(probe, mode="L")
        if bytes(mask) == bytes(notdef):
            return False
        if not any(bytes(mask)):
            return False
    return True


def load_title_font(size: int, *, candidates: Sequence[str] | None = None):
    """First installed font that passes the Vietnamese diacritics check."""
    from PIL import ImageFont

    names = list(candidates if candidates is not None else config.THUMBNAIL_FONT_CANDIDATES)
    searched = _windows_font_dirs()
    for name in names:
        paths = [Path(name)] if Path(name).is_absolute() else [d / name for d in searched]
        for path in paths:
            if not path.is_file():
                continue
            try:
                font = ImageFont.truetype(str(path), size)
            except OSError:
                continue
            if font_renders_vietnamese(font):
                return font
            logger.info("Font %s lacks Vietnamese diacritics; trying the next one.", path.name)
    raise ThumbnailError(
        "No installed font renders Vietnamese diacritics. "
        "Set THUMBNAIL_FONT_CANDIDATES to a font file that does."
    )


def wrap_by_pixel_width(text: str, font, max_width: float) -> list[str]:
    """
    Wrap on real drawn width, not on a character count.

    Vietnamese words vary wildly in drawn width, so a character limit either
    overflows the frame or wastes half of it.
    """
    words = str(text or "").split()
    if not words:
        return []
    lines: list[str] = []
    current = ""
    for word in words:
        trial = word if not current else f"{current} {word}"
        if font.getlength(trial) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _shade_caption_band(canvas, *, top_ratio: float = 0.56, strength: float = 0.90):
    """
    Blur and darken the lower band, fading in so there is no hard seam.

    A flat rectangle draws a visible line straight across the picture, and it
    also leaves the clip's own burned-in subtitles faintly showing through, so
    the wash ramps from nothing at the top of the band to ``strength`` at the
    bottom edge.
    """
    from PIL import Image, ImageFilter

    width, height = canvas.size
    band_top = int(height * top_ratio)
    band_height = height - band_top
    if band_height <= 1:
        return canvas

    band = canvas.crop((0, band_top, width, height))
    # Strong enough to smear the clip's burned-in subtitle glyphs, which a mild
    # blur plus a dark wash still left legible behind the title.
    blurred = band.filter(ImageFilter.GaussianBlur(radius=max(12, width // 26)))
    shade = Image.new("RGB", band.size, (0, 0, 0))

    # The ramp only softens the top edge and is fully opaque over the lower
    # two thirds; a gentle gradient left the clip's own burned-in subtitles
    # ghosting through behind the title at partial opacity.
    mask = (
        Image.linear_gradient("L")
        .resize((width, band_height))
        .point(lambda v: min(255, int(v * 3.2)))
    )
    darkened = Image.composite(
        Image.blend(blurred, shade, max(0.0, min(1.0, strength))), band, mask
    )
    canvas.paste(darkened, (0, band_top))
    return canvas


def compose_cover(
    frame_path: str | Path,
    destination: str | Path,
    *,
    title: str,
    handle: str = "",
    height: int | None = None,
) -> Path:
    """Scale the frame, darken the caption band, then draw title and channel tag."""
    from PIL import Image, ImageDraw, ImageFilter

    source = Path(frame_path).expanduser()
    target = Path(destination).expanduser()
    if not source.is_file():
        raise ThumbnailError(f"Cover frame not found: {source}")
    if target.suffix.lower() not in {".jpg", ".jpeg"}:
        raise ThumbnailError(f"Cover must be a .jpg file, got: {target.suffix or '(none)'}")

    out_h = int(height or config.THUMBNAIL_HEIGHT)
    with Image.open(source) as raw:
        frame = raw.convert("RGB")
        # Keep the clip's own aspect ratio; a 9:16 source stays 9:16.
        ratio = frame.width / max(1, frame.height)
        out_w = max(2, int(round(out_h * ratio)))
        canvas = frame.resize((out_w - out_w % 2, out_h - out_h % 2), Image.LANCZOS)

    width, image_height = canvas.size
    canvas = _shade_caption_band(canvas)

    draw = ImageDraw.Draw(canvas)
    margin = int(width * 0.07)
    max_text_width = width - margin * 2

    title_size = max(28, int(width * 0.072))
    font = load_title_font(title_size)
    lines = wrap_by_pixel_width(title, font, max_text_width)
    while len(lines) > 4 and title_size > 28:
        title_size = int(title_size * 0.88)
        font = load_title_font(title_size)
        lines = wrap_by_pixel_width(title, font, max_text_width)
    lines = lines[:4]

    line_height = int(title_size * 1.25)
    tag = str(handle or "").strip()
    tag_font = load_title_font(max(18, int(width * 0.036))) if tag else None
    tag_height = int(title_size * 0.85) if tag else 0

    block = line_height * len(lines) + tag_height
    y = image_height - int(image_height * 0.07) - block

    if tag_font is not None:
        # The clip already carries a burned tag along its top edge, so a second
        # one up there would sit on top of it; here it reads as a byline.
        draw.text(
            (margin, y),
            tag,
            font=tag_font,
            fill=(236, 236, 236),
            stroke_width=max(2, int(width * 0.003)),
            stroke_fill=(0, 0, 0),
        )
        y += tag_height

    for line in lines:
        draw.text(
            (margin, y),
            line,
            font=font,
            fill=(255, 255, 255),
            stroke_width=max(2, title_size // 14),
            stroke_fill=(0, 0, 0),
        )
        y += line_height

    target.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(target, format="JPEG", quality=int(config.THUMBNAIL_JPEG_QUALITY), optimize=True)
    logger.info("Wrote cover image: %s (%sx%s)", target, width, image_height)
    return target.resolve()


def generate_cover(
    video: str | Path,
    destination: str | Path,
    *,
    title: str,
    handle: str = "",
) -> Path:
    """Pick a frame from ``video`` and write the finished cover JPEG."""
    target = Path(destination).expanduser()
    with tempfile.TemporaryDirectory(prefix="coverframe_") as tmp:
        frame = Path(tmp) / "frame.jpg"
        pick_cover_frame(video, frame)
        return compose_cover(frame, target, title=title, handle=handle)
