"""Tests for Gemini translation polish."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from core.transcriber import TranscriptSegment
from core.translator_gemini import polish_segments_gemini


def test_polish_segments_gemini_updates_translations() -> None:
    segments = [
        TranscriptSegment(0.0, 1.0, "你好", translation="xin chao"),
        TranscriptSegment(1.0, 2.0, "世界", translation="the gioi"),
    ]
    fake_response = json.dumps(["Xin chào", "Thế giới"])

    with patch("core.translator_gemini._call_gemini", return_value=fake_response):
        with patch("core.translator_gemini.gemini_polish_enabled", return_value=True):
            out = polish_segments_gemini(segments, chunk_size=2)

    assert len(out) == 2
    assert out[0].translation == "Xin chào"
    assert out[1].translation == "Thế giới"
    assert out[0].start == 0.0
    assert out[0].text == "你好"


def test_polish_skipped_when_disabled() -> None:
    segments = [TranscriptSegment(0.0, 1.0, "你好", translation="a")]
    with patch("core.translator_gemini.gemini_polish_enabled", return_value=False):
        out = polish_segments_gemini(segments)
    assert out[0].translation == "a"
