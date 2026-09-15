import pytest
from pathlib import Path
from PIL import Image

from core.douyin_source.resolver import extract_douyin_urls
from core.watermark import create_channel_badge, build_badge_overlay_filter


def test_extract_douyin_urls_multiline():
    raw_text = """
    7.30 复制打开抖音，看看【小猫的日常】的作品 https://v.douyin.com/iLNxXx1/ 01/22
    https://v.douyin.com/iLNxXx2/
    Một link trùng: https://v.douyin.com/iLNxXx1/
    Chữ Hán: 7.30 复制打开抖音 https://www.douyin.com/video/7123456789012345678 
    """
    urls = extract_douyin_urls(raw_text)
    assert len(urls) == 3
    assert urls[0] == "https://v.douyin.com/iLNxXx1"
    assert urls[1] == "https://v.douyin.com/iLNxXx2"
    assert "7123456789012345678" in urls[2]


def test_create_channel_badge(tmp_path: Path):
    avatar_file = tmp_path / "avatar.png"
    im = Image.new("RGBA", (100, 100), (255, 0, 0, 255))
    im.save(avatar_file)

    badge_path = tmp_path / "badge.png"
    result = create_channel_badge(
        channel_name="Kênh Test Tiếng Việt",
        avatar_path=avatar_file,
        video_width=1080,
        video_height=1920,
        output_path=badge_path,
    )

    assert result.is_file()
    assert result.stat().st_size > 0
    with Image.open(result) as badge_im:
        assert badge_im.size[0] > 100
        assert badge_im.size[1] > 30


def test_build_badge_overlay_filter(tmp_path: Path):
    badge_path = tmp_path / "badge.png"
    badge_path.write_bytes(b"dummy")

    flt = build_badge_overlay_filter(
        badge_path=badge_path,
        video_size=(1080, 1920),
        position="top_center",
        in_label="v_in",
        out_label="v_out",
    )

    assert "overlay=" in flt
    assert "[v_out]" in flt
    assert "[v_in]" in flt
    assert "movie=" in flt


def test_build_badge_overlay_filter_custom_coords(tmp_path: Path):
    badge_path = tmp_path / "badge.png"
    badge_path.write_bytes(b"dummy")

    flt = build_badge_overlay_filter(
        badge_path=badge_path,
        video_size=(1080, 1920),
        position="0.500,0.120",
        in_label="v_in",
        out_label="v_out",
    )

    assert "overlay=x=(W-w)/2:y=H*0.1200[v_out]" in flt
