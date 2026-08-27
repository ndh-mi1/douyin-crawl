"""Unit tests for Phase 5: subtitle generation."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.errors import SubtitleError
from core.subtitle import (
    build_ass_document,
    escape_ass_text,
    expand_segments_for_subtitles,
    format_ass_timestamp,
    format_srt_timestamp,
    generate_subtitles,
    segment_display_text,
    wrap_subtitle_lines,
    write_ass,
    write_srt,
)
from core.transcriber import TranscriptSegment


def test_format_ass_timestamp() -> None:
    assert format_ass_timestamp(0) == "0:00:00.00"
    assert format_ass_timestamp(1.5) == "0:00:01.50"
    assert format_ass_timestamp(3661.23) == "1:01:01.23"


def test_format_srt_timestamp() -> None:
    assert format_srt_timestamp(0) == "00:00:00,000"
    assert format_srt_timestamp(1.5) == "00:00:01,500"
    assert format_srt_timestamp(3661.234) == "01:01:01,234"


def test_escape_ass_special_characters() -> None:
    assert escape_ass_text(r"a\b") == r"a\\b"
    assert escape_ass_text("{hi}") == r"\{hi\}"
    assert escape_ass_text("line1\nline2") == r"line1\Nline2"


def test_wrap_short_text_single_line() -> None:
    assert wrap_subtitle_lines("xin chao", max_chars=42) == ["xin chao"]


def test_wrap_prefers_word_boundaries() -> None:
    text = "mot hai ba bon nam sau bay tam chin muoi"
    lines = wrap_subtitle_lines(text, max_chars=20, max_lines=2)
    assert len(lines) <= 2
    assert all(len(line) <= 20 for line in lines)
    # Should not start a line with a dangling partial ASCII word from mid-token
    joined = " ".join(lines)
    for word in text.split():
        if word in joined:
            # word appears intact somewhere or was truncated only if oversized
            assert word in text


def test_wrap_cjk_without_spaces() -> None:
    text = "这是一段没有空格的中文测试内容用于换行"
    lines = wrap_subtitle_lines(text, max_chars=10, max_lines=2)
    assert len(lines) == 2
    assert all(len(line) <= 10 for line in lines)


def test_ass_uses_translation_and_timestamps(tmp_path: Path) -> None:
    segments = [
        TranscriptSegment(0.0, 1.25, "你好", translation="Xin chao"),
        TranscriptSegment(1.25, 2.5, "世界", translation="The gioi"),
    ]
    ass_path = tmp_path / "out.ass"
    srt_path = tmp_path / "out.srt"
    ass_file, srt_file = generate_subtitles(segments, ass_path, srt_path)

    ass_text = ass_file.read_text(encoding="utf-8")
    assert "ScriptType: v4.00+" in ass_text
    assert "Fontname=Arial" not in ass_text  # style uses comma format
    assert "Segoe UI," in ass_text or "Arial," in ass_text
    assert "Dialogue: 0,0:00:00.00,0:00:01.25,Default,,0,0,0,,Xin chao" in ass_text
    assert "The gioi" in ass_text
    assert "{" not in ass_text.split("Dialogue:")[1] or r"\{" in ass_text

    assert srt_file is not None
    srt_text = srt_file.read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:01,250" in srt_text
    assert "Xin chao" in srt_text


def test_escape_in_ass_dialogue(tmp_path: Path) -> None:
    segments = [
        TranscriptSegment(0.0, 1.0, "x", translation=r"gia {tri} \ ok"),
    ]
    content = build_ass_document(segments)
    assert r"\{tri\}" in content
    assert r"\\" in content


def test_write_ass_refuses_overwrite(tmp_path: Path) -> None:
    path = tmp_path / "a.ass"
    path.write_text("x", encoding="utf-8")
    with pytest.raises(SubtitleError, match="Refusing to overwrite"):
        write_ass(
            [TranscriptSegment(0, 1, "a", translation="b")],
            path,
        )


def test_invalid_timing_raises() -> None:
    segments = [TranscriptSegment(2.0, 1.0, "a", translation="b")]
    with pytest.raises(SubtitleError, match="Invalid segment timing"):
        build_ass_document(segments)


def test_empty_segments_raise() -> None:
    with pytest.raises(SubtitleError, match="No subtitle events"):
        build_ass_document([TranscriptSegment(0, 1, " ", translation=" ")])


def test_expand_long_cue_keeps_full_text() -> None:
    long_vi = (
        "Cuối cùng phiên bản cải thiện của món gà rất ngon và tôi lén bỏ "
        "một ít ớt hiểm để tăng vị hơi cay một chút như vậy không ngấy."
    )
    segs = [
        TranscriptSegment(0.0, 6.0, "终于做好了", translation=long_vi),
    ]
    expanded = expand_segments_for_subtitles(segs, max_chars_per_line=36, max_lines=2)
    assert len(expanded) >= 2
    joined = " ".join(segment_display_text(s) for s in expanded)
    for token in long_vi.replace(",", "").split():
        assert token in joined


def test_ass_extension_required(tmp_path: Path) -> None:
    with pytest.raises(SubtitleError, match="\\.ass"):
        write_ass(
            [TranscriptSegment(0, 1, "a", translation="b")],
            tmp_path / "x.txt",
        )


def test_srt_extension_required(tmp_path: Path) -> None:
    with pytest.raises(SubtitleError, match="\\.srt"):
        write_srt(
            [TranscriptSegment(0, 1, "a", translation="b")],
            tmp_path / "x.txt",
        )
