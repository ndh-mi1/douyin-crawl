"""Cover image: frame choice, Vietnamese-capable font, pixel-width wrapping."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from core.thumbnail import (
    FrameScore,
    ThumbnailError,
    candidate_times,
    compose_cover,
    font_renders_vietnamese,
    load_title_font,
    pick_cover_frame,
    resolve_title,
    wrap_by_pixel_width,
)
from core.transcriber import TranscriptSegment


def _frame(tmp_path: Path, name: str, colour: tuple[int, int, int]) -> Path:
    from PIL import Image

    path = tmp_path / name
    Image.new("RGB", (720, 1280), colour).save(path, format="JPEG")
    return path


def test_candidate_frames_skip_the_dark_opening_second() -> None:
    marks = candidate_times(100.0, 5, 0.08)
    assert marks[0] >= 8.0
    assert marks[-1] <= 92.0
    assert marks == sorted(marks)


def test_a_dark_fade_in_frame_scores_below_a_detailed_one() -> None:
    dark = FrameScore(time_s=0.0, brightness=6.0, detail=2.0)
    bright = FrameScore(time_s=30.0, brightness=120.0, detail=48.0)
    assert bright.score > dark.score
    assert dark.score == 0.0


def test_the_chosen_cover_frame_is_the_brightest_most_detailed_candidate(
    tmp_path: Path,
) -> None:
    from PIL import Image, ImageDraw

    def _fake_extract(video, time_s, destination):
        img = Image.new("RGB", (360, 640), (0, 0, 0))
        if time_s > 20.0:
            draw = ImageDraw.Draw(img)
            for x in range(0, 360, 12):
                draw.rectangle([x, 0, x + 6, 640], fill=(240, 240, 240))
        img.save(destination, format="JPEG")
        return destination

    out = tmp_path / "frame.jpg"
    with (
        patch("core.thumbnail.get_media_duration", return_value=60.0),
        patch("core.thumbnail._extract_frame", side_effect=_fake_extract),
    ):
        video = tmp_path / "v.mp4"
        video.write_bytes(b"mp4")
        chosen = pick_cover_frame(video, out, candidates=4, edge_skip=0.05)

    assert chosen > 20.0
    assert out.is_file()


def test_cover_frame_extraction_fails_loudly_when_ffmpeg_returns_nothing(
    tmp_path: Path,
) -> None:
    video = tmp_path / "v.mp4"
    video.write_bytes(b"mp4")
    with (
        patch("core.thumbnail.get_media_duration", return_value=10.0),
        patch("core.thumbnail._extract_frame", return_value=None),
    ):
        with pytest.raises(ThumbnailError, match="no usable cover frame"):
            pick_cover_frame(video, tmp_path / "frame.jpg")


def test_the_title_font_really_draws_vietnamese_diacritics() -> None:
    font = load_title_font(48)
    assert font_renders_vietnamese(font) is True


def test_a_font_without_vietnamese_glyphs_is_rejected() -> None:
    with pytest.raises(ThumbnailError, match="Vietnamese"):
        load_title_font(48, candidates=["definitely-not-a-font.ttf"])


def test_titles_wrap_on_drawn_width_not_on_a_character_count() -> None:
    font = load_title_font(40)
    text = "Cách nấu món gà chua ngọt đậm đà cho bữa cơm gia đình cuối tuần"
    lines = wrap_by_pixel_width(text, font, 400)

    assert len(lines) > 1
    assert all(font.getlength(line) <= 400 for line in lines)
    assert " ".join(lines) == text


def test_the_cover_title_prefers_the_translated_douyin_title() -> None:
    segments = [TranscriptSegment(0.0, 1.0, "你好", translation="Xin chào")]
    title = resolve_title(
        "糖醋鸡的做法", segments, translate=lambda _: "Cách làm gà chua ngọt"
    )
    assert title == "Cách làm gà chua ngọt"


def test_the_douyin_hashtag_block_is_dropped_before_translating() -> None:
    """Translated hashtags read as noise across the cover."""
    seen: list[str] = []

    def _spy(text: str) -> str:
        seen.append(text)
        return "Vòng tay ngọc từ xương cừu"

    title = resolve_title(
        "一根羊骨头，竟能做出一枚玉手镯？ #科普 #抖音精选计划 #羊骨制玉",
        [],
        translate=_spy,
    )

    assert "#" not in seen[0]
    assert "科普" not in seen[0]
    assert title == "Vòng tay ngọc từ xương cừu"


def test_the_cover_title_falls_back_to_the_first_vietnamese_cue() -> None:
    segments = [
        TranscriptSegment(0.0, 1.0, "", translation=""),
        TranscriptSegment(1.0, 2.0, "你好", translation="Hôm nay tôi nấu món này"),
    ]

    def _broken(_: str) -> str:
        raise RuntimeError("MT down")

    assert resolve_title("糖醋鸡", segments, translate=_broken) == (
        "Hôm nay tôi nấu món này"
    )
    assert resolve_title(None, segments) == "Hôm nay tôi nấu món này"


def test_the_cover_keeps_the_clips_aspect_ratio_and_writes_a_jpeg(
    tmp_path: Path,
) -> None:
    from PIL import Image

    frame = _frame(tmp_path, "frame.jpg", (60, 90, 140))
    out = compose_cover(
        frame,
        tmp_path / "cover.jpg",
        title="Bí quyết ướp thịt mềm ngọt tự nhiên",
        handle="@kienthucnhanloai",
        height=960,
    )

    assert out.is_file()
    with Image.open(out) as img:
        assert img.format == "JPEG"
        assert abs(img.width / img.height - 720 / 1280) < 0.01
        assert img.height == 960


def test_the_cover_refuses_a_non_jpeg_destination(tmp_path: Path) -> None:
    frame = _frame(tmp_path, "frame.jpg", (60, 90, 140))
    with pytest.raises(ThumbnailError, match="\\.jpg"):
        compose_cover(frame, tmp_path / "cover.png", title="Xin chào")


def test_the_caption_band_is_darkened_so_white_text_stays_readable(
    tmp_path: Path,
) -> None:
    from PIL import Image, ImageStat

    frame = _frame(tmp_path, "bright.jpg", (250, 250, 250))
    out = compose_cover(
        frame, tmp_path / "cover.jpg", title="Chữ trắng trên nền sáng", height=960
    )

    with Image.open(out) as img:
        band = img.convert("L").crop((0, int(img.height * 0.75), img.width, img.height))
        assert ImageStat.Stat(band).mean[0] < 120


def test_the_bands_wash_hides_the_clips_own_burned_in_subtitles(
    tmp_path: Path,
) -> None:
    """A partial wash left the original Vietnamese line ghosting behind ours."""
    from PIL import Image, ImageDraw, ImageStat

    from core.thumbnail import _shade_caption_band

    canvas = Image.new("RGB", (720, 1280), (40, 60, 90))
    draw = ImageDraw.Draw(canvas)
    for y in range(1000, 1100, 12):
        draw.rectangle([40, y, 680, y + 6], fill=(255, 255, 255))

    before = ImageStat.Stat(canvas.convert("L").crop((0, 1000, 720, 1100))).stddev[0]
    washed = _shade_caption_band(canvas)
    after = ImageStat.Stat(washed.convert("L").crop((0, 1000, 720, 1100))).stddev[0]

    assert after < before / 8


def test_frame_grabs_never_run_through_a_shell(tmp_path: Path) -> None:
    from core.thumbnail import _extract_frame

    video = tmp_path / "v.mp4"
    video.write_bytes(b"mp4")
    completed = subprocess.CompletedProcess(["ffmpeg"], 1, "", "")
    with (
        patch("core.thumbnail.require_ffmpeg", return_value="ffmpeg"),
        patch("core.thumbnail.subprocess.run", return_value=completed) as run_mock,
    ):
        assert _extract_frame(video, 3.0, tmp_path / "f.jpg") is None
    assert run_mock.call_args.kwargs.get("shell") is False
