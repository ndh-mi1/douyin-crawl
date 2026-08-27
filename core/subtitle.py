"""ASS / SRT subtitle generation from translated transcript segments."""

from __future__ import annotations

import logging
import re
from pathlib import Path

import config
from core.errors import SubtitleError
from core.transcriber import TranscriptSegment

logger = logging.getLogger(__name__)

# ASS alignment: 2 = bottom-center (numpad layout)
DEFAULT_ALIGNMENT = 2


def resolve_subtitle_style_for_video(
    width: int,
    height: int,
    *,
    font: str | None = None,
) -> dict[str, int | str]:
    """
    Tune ASS style for vertical (9:16) vs landscape sources.

    Returns kwargs for ``build_ass_document`` / ``generate_subtitles``.
    """
    w = max(1, int(width))
    h = max(1, int(height))
    font_name = (font or config.SUBTITLE_FONT or "Segoe UI").strip() or "Segoe UI"
    is_vertical = h > w * 1.05
    if is_vertical:
        scale = h / 1080.0
        font_size = max(34, int(round(42 * scale * 1.12)))
        margin_v = max(64, int(round(h * 0.085)))
        max_chars = max(12, int(round(36 * (w / 1920.0) * 2.2)))
    else:
        font_size = int(config.SUBTITLE_FONT_SIZE)
        margin_v = int(config.SUBTITLE_MARGIN_V)
        max_chars = int(config.MAX_CHARS_PER_LINE)
    return {
        "font": font_name,
        "font_size": font_size,
        "margin_v": margin_v,
        "max_chars_per_line": max_chars,
        "play_res_x": w,
        "play_res_y": h,
    }


def format_ass_timestamp(seconds: float) -> str:
    """Format seconds as ASS time H:MM:SS.cc"""
    if seconds < 0:
        seconds = 0.0
    total_cs = int(round(seconds * 100.0))
    hours, rem = divmod(total_cs, 3600 * 100)
    minutes, rem = divmod(rem, 60 * 100)
    secs, cs = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"


def format_srt_timestamp(seconds: float) -> str:
    """Format seconds as SRT time HH:MM:SS,mmm"""
    if seconds < 0:
        seconds = 0.0
    total_ms = int(round(seconds * 1000.0))
    hours, rem = divmod(total_ms, 3600 * 1000)
    minutes, rem = divmod(rem, 60 * 1000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def escape_ass_text(text: str) -> str:
    """Escape characters that break ASS dialogue text."""
    escaped = text.replace("\\", r"\\")
    escaped = escaped.replace("{", r"\{")
    escaped = escaped.replace("}", r"\}")
    escaped = escaped.replace("\r\n", "\n").replace("\r", "\n")
    escaped = escaped.replace("\n", r"\N")
    return escaped


def wrap_subtitle_lines(
    text: str,
    max_chars: int | None = None,
    max_lines: int = 2,
) -> list[str]:
    """
    Wrap subtitle text into at most `max_lines` lines (default 1–2).

    Prefers breaking on whitespace; avoids mid-word breaks when possible.
    Dense strings without spaces are hard-wrapped by character count.
    """
    if max_lines < 1:
        raise SubtitleError("max_lines must be >= 1")
    limit = max_chars if max_chars is not None else config.MAX_CHARS_PER_LINE
    if limit < 1:
        raise SubtitleError("max_chars_per_line must be >= 1")

    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []
    if len(cleaned) <= limit:
        return [cleaned]

    if " " not in cleaned:
        chunks = [
            cleaned[i : i + limit] for i in range(0, len(cleaned), limit)
        ]
        return chunks[:max_lines]

    tokens = cleaned.split(" ")
    lines: list[str] = []
    index = 0

    while index < len(tokens) and len(lines) < max_lines:
        is_last_line = len(lines) == max_lines - 1
        current_parts: list[str] = []

        while index < len(tokens):
            token = tokens[index]
            candidate = token if not current_parts else " ".join(current_parts + [token])

            if len(candidate) <= limit:
                current_parts.append(token)
                index += 1
                continue

            if current_parts:
                break

            # Single token longer than limit: hard-wrap this token.
            if is_last_line:
                current_parts.append(token[:limit])
                index += 1
                break

            current_parts.append(token[:limit])
            tokens[index] = token[limit:]
            if not tokens[index]:
                index += 1
            break

        if current_parts:
            lines.append(" ".join(current_parts))
        elif index < len(tokens):
            # Safety: advance to avoid infinite loop
            lines.append(tokens[index][:limit])
            index += 1

        if is_last_line:
            break

    return lines[:max_lines]


def segment_display_text(segment: TranscriptSegment) -> str:
    """Prefer Vietnamese translation; fall back to source text."""
    if segment.translation and segment.translation.strip():
        return segment.translation.strip()
    if segment.text and segment.text.strip():
        return segment.text.strip()
    return ""


def _split_display_units(text: str) -> list[str]:
    """Split display text into clause-sized units."""
    cleaned = re.sub(r"\s+", " ", (text or "").strip())
    if not cleaned:
        return []
    parts = [
        p.strip()
        for p in re.split(r"(?<=[.!?…,;:，。！？、])\s*", cleaned)
        if p.strip()
    ]
    return parts if parts else [cleaned]


def expand_segments_for_subtitles(
    segments: list[TranscriptSegment],
    *,
    max_chars_per_line: int | None = None,
    max_lines: int = 2,
) -> list[TranscriptSegment]:
    """
    Split overly long cues so ASS wrapping does not silently truncate text.

    Timing is distributed by character weight within the original start/end.
    """
    limit = (
        config.MAX_CHARS_PER_LINE if max_chars_per_line is None else max_chars_per_line
    )
    capacity = max(1, int(limit) * max(1, int(max_lines)))
    expanded: list[TranscriptSegment] = []

    for seg in segments:
        display = segment_display_text(seg)
        if not display:
            continue
        if len(display) <= capacity:
            expanded.append(
                TranscriptSegment(
                    start=seg.start,
                    end=seg.end,
                    text=seg.text,
                    translation=seg.translation,
                )
            )
            continue

        units = _split_display_units(display)
        groups: list[str] = []
        current = ""
        for unit in units:
            candidate = unit if not current else f"{current} {unit}"
            if current and len(candidate) > capacity:
                groups.append(current)
                current = unit
            else:
                current = candidate
        if current:
            groups.append(current)

        # Hard-wrap any leftover group that is still too long.
        final_groups: list[str] = []
        for group in groups:
            if len(group) <= capacity:
                final_groups.append(group)
                continue
            wrapped = wrap_subtitle_lines(group, max_chars=limit, max_lines=99)
            chunk: list[str] = []
            for line in wrapped:
                trial = " ".join(chunk + [line]).strip()
                if chunk and len(trial) > capacity:
                    final_groups.append(" ".join(chunk))
                    chunk = [line]
                else:
                    chunk.append(line)
            if chunk:
                final_groups.append(" ".join(chunk))

        total_chars = sum(max(1, len(g)) for g in final_groups) or 1
        span = max(0.05, float(seg.end) - float(seg.start))
        cursor = float(seg.start)
        for index, group in enumerate(final_groups):
            weight = max(1, len(group)) / total_chars
            dur = span * weight
            end = float(seg.end) if index == len(final_groups) - 1 else cursor + dur
            if end <= cursor:
                end = cursor + 0.05
            expanded.append(
                TranscriptSegment(
                    start=cursor,
                    end=end,
                    text=seg.text if index == 0 else "",
                    translation=group,
                )
            )
            cursor = end

    return expanded


def build_ass_document(
    segments: list[TranscriptSegment],
    *,
    font: str | None = None,
    font_size: int | None = None,
    margin_v: int | None = None,
    outline: int | None = None,
    alignment: int | None = None,
    max_chars_per_line: int | None = None,
    play_res_x: int | None = None,
    play_res_y: int | None = None,
) -> str:
    """Build a full ASS file contents string."""
    font_name = font or config.SUBTITLE_FONT
    size = config.SUBTITLE_FONT_SIZE if font_size is None else font_size
    margin = config.SUBTITLE_MARGIN_V if margin_v is None else margin_v
    outline_w = config.SUBTITLE_OUTLINE if outline is None else outline
    align = (
        config.SUBTITLE_ALIGNMENT if alignment is None else alignment
    )
    max_chars = (
        config.MAX_CHARS_PER_LINE if max_chars_per_line is None else max_chars_per_line
    )
    res_x = int(play_res_x or 1920)
    res_y = int(play_res_y or 1080)

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {res_x}\n"
        f"PlayResY: {res_y}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n"
        "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Default,{font_name},{size},&H00FFFFFF,&H000000FF,"
        f"&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,{outline_w},0,"
        f"{align},40,40,{margin},1\n"
        "\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    events: list[str] = []
    display_segments = expand_segments_for_subtitles(
        segments,
        max_chars_per_line=max_chars,
        max_lines=2,
    )
    for seg in display_segments:
        display = segment_display_text(seg)
        if not display:
            continue
        if seg.end < seg.start:
            raise SubtitleError(
                f"Invalid segment timing: end ({seg.end}) < start ({seg.start})"
            )
        lines = wrap_subtitle_lines(display, max_chars=max_chars, max_lines=2)
        if not lines:
            continue
        body = escape_ass_text("\n".join(lines))
        start = format_ass_timestamp(seg.start)
        end = format_ass_timestamp(seg.end)
        events.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{body}")

    if not events:
        raise SubtitleError("No subtitle events to write (empty translations/text).")

    return header + "\n".join(events) + "\n"


def build_srt_document(
    segments: list[TranscriptSegment],
    *,
    max_chars_per_line: int | None = None,
) -> str:
    """Build SRT contents (debug / interchange)."""
    max_chars = (
        config.MAX_CHARS_PER_LINE if max_chars_per_line is None else max_chars_per_line
    )
    blocks: list[str] = []
    index = 1
    display_segments = expand_segments_for_subtitles(
        segments,
        max_chars_per_line=max_chars,
        max_lines=2,
    )
    for seg in display_segments:
        display = segment_display_text(seg)
        if not display:
            continue
        if seg.end < seg.start:
            raise SubtitleError(
                f"Invalid segment timing: end ({seg.end}) < start ({seg.start})"
            )
        lines = wrap_subtitle_lines(display, max_chars=max_chars, max_lines=2)
        if not lines:
            continue
        start = format_srt_timestamp(seg.start)
        end = format_srt_timestamp(seg.end)
        blocks.append(f"{index}\n{start} --> {end}\n" + "\n".join(lines))
        index += 1

    if not blocks:
        raise SubtitleError("No SRT cues to write (empty translations/text).")

    return "\n\n".join(blocks) + "\n"


def _write_text_file(path: Path, content: str) -> Path:
    if path.exists():
        raise SubtitleError(f"Refusing to overwrite existing file: {path.resolve()}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path.resolve()


def write_ass(
    segments: list[TranscriptSegment],
    output_path: str | Path,
    **style_kwargs,
) -> Path:
    """Write an ASS subtitle file."""
    destination = Path(output_path).expanduser()
    if destination.suffix.lower() != ".ass":
        raise SubtitleError(
            f"ASS output must use a .ass extension, got: {destination.suffix or '(none)'}"
        )
    content = build_ass_document(segments, **style_kwargs)
    resolved = _write_text_file(destination, content)
    logger.info(
        "Wrote ASS subtitles: %s (%s events)",
        resolved,
        content.count("Dialogue:"),
    )
    return resolved


def write_srt(
    segments: list[TranscriptSegment],
    output_path: str | Path,
    **style_kwargs,
) -> Path:
    """Write an SRT subtitle file (optional debug output)."""
    destination = Path(output_path).expanduser()
    if destination.suffix.lower() != ".srt":
        raise SubtitleError(
            f"SRT output must use a .srt extension, got: {destination.suffix or '(none)'}"
        )
    # SRT builder only accepts max_chars_per_line among style kwargs
    max_chars = style_kwargs.get("max_chars_per_line")
    content = build_srt_document(segments, max_chars_per_line=max_chars)
    resolved = _write_text_file(destination, content)
    logger.info("Wrote SRT subtitles: %s", resolved)
    return resolved


def generate_subtitles(
    segments: list[TranscriptSegment],
    ass_path: str | Path,
    srt_path: str | Path | None = None,
    **style_kwargs,
) -> tuple[Path, Path | None]:
    """Generate ASS and optionally SRT from translated segments."""
    ass_file = write_ass(segments, ass_path, **style_kwargs)
    srt_file = write_srt(segments, srt_path, **style_kwargs) if srt_path else None
    return ass_file, srt_file
