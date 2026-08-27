"""Tests for vertical subtitle style resolution."""

from core.subtitle import resolve_subtitle_style_for_video


def test_vertical_video_larger_margin_and_chars() -> None:
    style = resolve_subtitle_style_for_video(720, 1280)
    assert style["play_res_x"] == 720
    assert style["play_res_y"] == 1280
    assert style["margin_v"] >= 64
    assert style["font_size"] >= 34
    assert style["max_chars_per_line"] >= 12


def test_landscape_uses_defaults() -> None:
    style = resolve_subtitle_style_for_video(1920, 1080)
    assert style["margin_v"] == 48
    assert style["max_chars_per_line"] == 36
