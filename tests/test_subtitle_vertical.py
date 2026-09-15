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


def test_subtitle_inside_cover_bar() -> None:
    # 720x1280 video, blur bar at 71% to 84% from top
    h = 1280
    cover_top = 0.71
    cover_bottom = 0.84
    style = resolve_subtitle_style_for_video(
        720, h, cover_top=cover_top, cover_bottom=cover_bottom
    )
    margin_v = style["margin_v"]
    # margin_v is distance from screen bottom to text baseline
    # Blur bar spans: bottom at (1.0 - 0.84)*1280 = 204.8px from bottom, top at (1.0 - 0.71)*1280 = 371.2px
    assert margin_v > (1.0 - cover_bottom) * h
    assert margin_v < (1.0 - cover_top) * h
    # Center of blur bar from bottom is 22.5% * 1280 = 288px.
    # Text baseline should be centered within blur bar (~250-265px)
    assert 240 <= margin_v <= 275

