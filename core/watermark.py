"""
Channel Branding Badge and Watermark for Douyin Videos.

Generates a sleek, modern pill badge [ (○ Avatar)  Channel Name ] using Pillow
and provides FFmpeg overlay filters to burn the badge onto videos at safe-zone
positions without obstructing subtitles or platform UI.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Sequence

from PIL import Image, ImageDraw, ImageFont

import config
from core.thumbnail import load_title_font

logger = logging.getLogger(__name__)


def create_channel_badge(
    channel_name: str = "",
    avatar_path: Path | str | None = None,
    *,
    video_width: int = 720,
    video_height: int = 1280,
    output_path: Path | str,
    font_candidates: Sequence[str] | None = None,
) -> Path:
    """
    Generate a transparent PNG badge with circular avatar and channel name.

    Returns the resolved output_path.
    """
    out_file = Path(output_path).expanduser().resolve()
    out_file.parent.mkdir(parents=True, exist_ok=True)

    name = str(channel_name or "").strip()
    av_file = Path(avatar_path).expanduser().resolve() if avatar_path else None
    has_avatar = bool(av_file and av_file.is_file())

    # If neither is provided, create a 1x1 transparent PNG
    if not name and not has_avatar:
        empty = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
        empty.save(out_file, format="PNG")
        return out_file

    # Scale factor based on video resolution (720x1280 reference)
    ref_dim = min(max(100, video_width), max(100, video_height))
    scale = max(0.6, min(2.5, ref_dim / 720.0))

    base_h = 52
    h = int(round(base_h * scale))
    avatar_size = h - int(round(8 * scale))

    # Font sizing & measurement
    font_size = max(13, int(round(h * 0.40)))
    try:
        font = load_title_font(font_size, candidates=font_candidates)
    except Exception as exc:
        logger.warning("Falling back to default font for badge: %s", exc)
        font = ImageFont.load_default()

    dummy = Image.new("RGBA", (1, 1))
    dummy_draw = ImageDraw.Draw(dummy)

    text_w = 0
    text_h = 0
    if name:
        bbox = dummy_draw.textbbox((0, 0), name, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]

    padding_x = int(round(12 * scale))
    spacing = int(round(9 * scale)) if (has_avatar and name) else 0

    if has_avatar and name:
        total_w = padding_x + avatar_size + spacing + text_w + padding_x + int(round(2 * scale))
    elif has_avatar and not name:
        total_w = avatar_size + int(round(8 * scale))
        h = total_w
        avatar_size = h - int(round(8 * scale))
    else:  # name only
        total_w = padding_x + text_w + padding_x

    badge = Image.new("RGBA", (total_w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(badge)

    # Draw pill capsule background
    draw.rounded_rectangle(
        [(0, 0), (total_w - 1, h - 1)],
        radius=h // 2,
        fill=(12, 18, 15, 175),  # Deep evergreen dark glass
        outline=(255, 255, 255, 55),
        width=1,
    )

    curr_x = padding_x
    if has_avatar and av_file is not None:
        try:
            with Image.open(av_file) as raw_av:
                av_rgba = raw_av.convert("RGBA")

                # Center crop square
                min_side = min(av_rgba.width, av_rgba.height)
                left = (av_rgba.width - min_side) // 2
                top = (av_rgba.height - min_side) // 2
                cropped = av_rgba.crop((left, top, left + min_side, top + min_side))
                resized = cropped.resize((avatar_size, avatar_size), Image.LANCZOS)

                # 4x supersampled smooth circular mask
                mask_res = avatar_size * 4
                mask = Image.new("L", (mask_res, mask_res), 0)
                mask_draw = ImageDraw.Draw(mask)
                mask_draw.ellipse([(0, 0), (mask_res - 1, mask_res - 1)], fill=255)
                mask = mask.resize((avatar_size, avatar_size), Image.LANCZOS)

                circ_av = Image.new("RGBA", (avatar_size, avatar_size), (0, 0, 0, 0))
                circ_av.paste(resized, (0, 0), mask)

                # Crisp circular white border
                av_draw = ImageDraw.Draw(circ_av)
                av_draw.ellipse(
                    [(0, 0), (avatar_size - 1, avatar_size - 1)],
                    outline=(255, 255, 255, 210),
                    width=max(1, int(round(1.5 * scale))),
                )

                av_y = (h - avatar_size) // 2
                badge.paste(circ_av, (curr_x, av_y), circ_av)
                curr_x += avatar_size + spacing
        except Exception as exc:
            logger.warning("Could not load avatar for badge %s: %s", av_file, exc)

    if name:
        text_y = (h - text_h) // 2 - int(round(2 * scale))
        draw.text((curr_x, text_y), name, font=font, fill=(245, 245, 240, 245))

    badge.save(out_file, format="PNG")
    logger.info("Saved channel badge: %s (%dx%d)", out_file, total_w, h)
    return out_file


def get_badge_overlay_coordinates(
    video_width: int,
    video_height: int,
    position: str = "top_center",
) -> tuple[str, str]:
    """
    Return FFmpeg overlay coordinate expressions (x, y) based on position.
    Supports preset names ('top_center', 'top_left', etc.) or coordinate
    tuples like 'x:0.5,y:0.065' or '0.5,0.065'.
    """
    raw = (position or "top_center").strip().lower()

    # Parse custom x,y format e.g. "0.5,0.065" or "x:0.5,y:0.065"
    if "," in raw:
        parts = raw.split(",")
        try:
            x_str = parts[0].replace("x:", "").strip()
            y_str = parts[1].replace("y:", "").strip()
            x_val = float(x_str)
            y_val = float(y_str)

            # y_val is fractional 0.0 to 1.0 (relative to video height)
            y_expr = f"H*{max(0.01, min(0.95, y_val)):.4f}"

            # x_val is fractional 0.0 to 1.0 (0.5 = center, 0.0 = left, 1.0 = right)
            if abs(x_val - 0.5) < 0.03:
                x_expr = "(W-w)/2"
            elif x_val < 0.35:
                margin = max(16, int(round(video_width * max(0.02, x_val))))
                x_expr = str(margin)
            elif x_val > 0.65:
                margin = max(16, int(round(video_width * max(0.02, 1.0 - x_val))))
                x_expr = f"W-w-{margin}"
            else:
                x_expr = f"W*{max(0.02, min(0.98, x_val)):.4f}-w/2"

            return x_expr, y_expr
        except (ValueError, IndexError):
            pass

    margin_top = max(40, int(round(video_height * 0.065)))
    margin_side = max(24, int(round(video_width * 0.05)))

    if raw in {"top_left", "left"}:
        return str(margin_side), str(margin_top)
    if raw in {"top_right", "right"}:
        return f"W-w-{margin_side}", str(margin_top)
    if raw in {"bottom_left"}:
        margin_bot = max(100, int(round(video_height * 0.14)))
        return str(margin_side), f"H-h-{margin_bot}"
    # Default: top_center
    return "(W-w)/2", str(margin_top)


def build_badge_overlay_filter(
    badge_path: Path | str,
    video_size: tuple[int, int] | None = None,
    position: str = "top_center",
    in_label: str = "covered",
    out_label: str = "with_badge",
) -> str:
    """
    Generate an FFmpeg filter_complex fragment applying the watermark badge:
    e.g. movie='C\\:/path/badge.png'[badge]; [covered][badge]overlay=(W-w)/2:90[with_badge]
    """
    posix = Path(badge_path).resolve().as_posix()
    escaped = posix.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")

    vw = video_size[0] if video_size else 720
    vh = video_size[1] if video_size else 1280
    x, y = get_badge_overlay_coordinates(vw, vh, position=position)

    return f"movie='{escaped}'[badge];[{in_label}][badge]overlay=x={x}:y={y}[{out_label}]"
