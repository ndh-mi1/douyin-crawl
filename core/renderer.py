"""Final video render: burn ASS subtitles (and optional dubbed audio) via FFmpeg."""

from __future__ import annotations

import logging
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import config
from core.audio_mix import aac_output_args, build_dub_mix_filter
from core.encoder_probe import encoder_quality_args, resolve_video_encoder
from core.errors import RenderError, VideoInputError
from core.ffmpeg_utils import get_video_dimensions, require_ffmpeg

logger = logging.getLogger(__name__)


def _safe_cmd_for_log(cmd: list[str]) -> str:
    return " ".join(cmd)


def _escaped_ass_filename(subtitle_path: Path) -> str:
    posix = subtitle_path.resolve().as_posix()
    escaped = posix.replace("\\", "/")
    escaped = escaped.replace(":", r"\:")
    escaped = escaped.replace("'", r"\'")
    escaped = escaped.replace("[", r"\[")
    escaped = escaped.replace("]", r"\]")
    return escaped


def ffmpeg_ass_path(subtitle_path: Path) -> str:
    """Return the escaped absolute path portion (without filter wrapper)."""
    return _escaped_ass_filename(subtitle_path)


def ffmpeg_ass_filter(subtitle_path: Path) -> str:
    """
    Simple `-vf` ASS burn (no cover bar).

    Prefer `build_video_filters()` for the full cover+ASS path.
    """
    return f"ass=filename='{_escaped_ass_filename(subtitle_path)}'"


def cover_bar_ratio(video_size: tuple[int, int] | None = None) -> float:
    """
    How much of the frame bottom to frost over.

    Douyin burns its Chinese subtitles around 68–76% of the height on vertical
    clips, so a thin bottom strip leaves them showing next to our Vietnamese
    line. Landscape clips put them much closer to the edge and a tall band
    would swallow the picture, hence the two settings.
    """
    wide = bool(video_size and video_size[0] > video_size[1])
    raw = config.COVER_BAR_HEIGHT_RATIO_WIDE if wide else config.COVER_BAR_HEIGHT_RATIO
    return max(0.05, min(0.45, float(raw)))


def build_video_filters(
    subtitle_path: Path,
    *,
    cover_old_subs: bool | None = None,
    video_size: tuple[int, int] | None = None,
    cover_top: float | None = None,
    cover_bottom: float | None = None,
    watermark_image: Path | str | None = None,
    watermark_pos: str = "top_center",
) -> tuple[str, str]:
    """
    Build FFmpeg video filter args.

    Returns:
        (mode, value) where mode is "-vf" or "-filter_complex".

    When COVER_OLD_SUBS is enabled, blur the specified band (cover_top..cover_bottom)
    or default bottom band, overlay it. If watermark_image is provided, overlay the
    badge, then burn Vietnamese ASS.
    """
    ass = f"ass=filename='{_escaped_ass_filename(subtitle_path)}'"
    use_cover = cover_old_subs if cover_old_subs is not None else config.COVER_OLD_SUBS
    has_badge = bool(watermark_image and Path(watermark_image).is_file())

    if not use_cover and not has_badge:
        return "-vf", ass

    if not use_cover and has_badge:
        from core.watermark import build_badge_overlay_filter

        badge_graph = build_badge_overlay_filter(
            watermark_image,
            video_size=video_size,
            position=watermark_pos,
            in_label="0:v",
            out_label="with_badge",
        )
        graph = f"{badge_graph};[with_badge]{ass}[vout]"
        return "-filter_complex", graph

    radius = max(1, int(config.COVER_BAR_BLUR_RADIUS))
    power = max(1, int(config.COVER_BAR_BLUR_POWER))
    feather = max(0.01, min(0.08, float(config.COVER_BAR_FEATHER_RATIO)))

    if cover_top is not None and cover_bottom is not None:
        c_top = max(0.0, min(0.98, float(cover_top)))
        c_bottom = max(c_top + 0.02, min(1.0, float(cover_bottom)))
        h_ratio = c_bottom - c_top

        passes = max(3, min(6, power // 2 or 3))
        band_px = max(16, int(720 * h_ratio))
        r = max(2, min(band_px // 6, radius // 3 or 8))
        blur_chain = ",".join([f"boxblur={r}:2"] * max(3, passes))

        cover_part = (
            f"[0:v]split=2[base][hard];"
            f"[hard]crop=iw:ih*{h_ratio:.4f}:0:ih*{c_top:.4f},{blur_chain}[hardbar];"
            f"[base][hardbar]overlay=0:H*{c_top:.4f}[covered]"
        )
    else:
        ratio = cover_bar_ratio(video_size)
        passes = max(3, min(6, power // 2 or 3))
        band_px = max(16, int(720 * ratio))
        r = max(2, min(band_px // 6, radius // 3 or 8))
        blur_chain = ",".join([f"boxblur={r}:2"] * max(3, passes))

        cover_part = (
            f"[0:v]split=2[base][hard];"
            f"[hard]crop=iw:ih*{ratio}:0:ih-ih*{ratio},{blur_chain}[hardbar];"
            f"[base][hardbar]overlay=0:H-h[covered]"
        )

    if has_badge:
        from core.watermark import build_badge_overlay_filter

        badge_graph = build_badge_overlay_filter(
            watermark_image,
            video_size=video_size,
            position=watermark_pos,
            in_label="covered",
            out_label="with_badge",
        )
        graph = f"{cover_part};{badge_graph};[with_badge]{ass}[vout]"
    else:
        graph = f"{cover_part};[covered]{ass}[vout]"

    return "-filter_complex", graph


def _video_graph_to_vout(
    subtitle_path: Path,
    *,
    cover_old_subs: bool | None = None,
    video_size: tuple[int, int] | None = None,
    cover_top: float | None = None,
    cover_bottom: float | None = None,
    watermark_image: Path | str | None = None,
    watermark_pos: str = "top_center",
) -> str:
    """Return a filter_complex fragment that ends with [vout]."""
    mode, value = build_video_filters(
        subtitle_path,
        cover_old_subs=cover_old_subs,
        video_size=video_size,
        cover_top=cover_top,
        cover_bottom=cover_bottom,
        watermark_image=watermark_image,
        watermark_pos=watermark_pos,
    )
    if mode == "-filter_complex":
        return value
    return f"[0:v]{value}[vout]"


def render_subtitle(
    video_path: str | Path,
    subtitle_path: str | Path,
    output_path: str | Path,
    *,
    audio_path: str | Path | None = None,
    mix_with_original: bool = False,
    original_volume: float | None = None,
    dub_volume: float | None = None,
    video_codec: str | None = None,
    audio_codec: str | None = None,
    crf: int | None = None,
    copy_audio: bool = True,
    cover_old_subs: bool | None = None,
    cover_top: float | None = None,
    cover_bottom: float | None = None,
    watermark_image: Path | str | None = None,
    watermark_pos: str = "top_center",
    on_heartbeat: Callable[[], None] | None = None,
) -> Path:

    """
    Burn ASS subtitles into a video and write an H.264 MP4.

    - Preserves resolution/aspect (no scale filter).
    - Does not force FPS (keeps source timing).
    - Optional bottom-region boxblur to obscure burned-in source subtitles.
    - Default: stream-copy original audio when no separate dub track is provided
      and `copy_audio` is True.
    - If `audio_path` is set and `mix_with_original` is False, mux that track as AAC.
    - If `audio_path` is set and `mix_with_original` is True, duck original under dub
      via `amix` (volumes from config / kwargs).
    """
    video = Path(video_path).expanduser()
    subtitle = Path(subtitle_path).expanduser()
    destination = Path(output_path).expanduser()
    dub = Path(audio_path).expanduser() if audio_path else None

    if not video.is_file():
        raise VideoInputError(
            f"Video file does not exist or is not a file: {video}",
            stage="render",
        )
    if not subtitle.is_file():
        raise RenderError(f"Subtitle file does not exist: {subtitle}")
    if subtitle.suffix.lower() != ".ass":
        raise RenderError(
            f"Renderer expects an .ass subtitle file, got: {subtitle.suffix or '(none)'}"
        )
    if dub is not None and not dub.is_file():
        raise RenderError(f"Dubbed audio file does not exist: {dub}")
    if mix_with_original and dub is None:
        raise RenderError("mix_with_original=True requires audio_path (dub track).")

    if destination.exists():
        if destination.is_dir():
            raise RenderError(
                f"output_path must be a file path, not a directory: {destination}"
            )
        raise RenderError(
            f"Refusing to overwrite existing file: {destination.resolve()}"
        )

    if destination.suffix.lower() != ".mp4":
        raise RenderError(
            f"Output must use a .mp4 extension, got: {destination.suffix or '(none)'}"
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_path = require_ffmpeg()

    acodec = audio_codec or config.OUTPUT_AUDIO_CODEC
    quality = config.OUTPUT_CRF if crf is None else crf
    if video_codec:
        vcodec = video_codec
    elif (config.OUTPUT_VIDEO_CODEC or "libx264").strip().lower() != "libx264":
        vcodec = config.OUTPUT_VIDEO_CODEC
    else:
        vcodec = resolve_video_encoder()
    quality_args = encoder_quality_args(vcodec, int(quality))

    ovol = (
        config.DUB_ORIGINAL_VOLUME
        if original_volume is None
        else float(original_volume)
    )
    dvol = config.DUB_TTS_VOLUME if dub_volume is None else float(dub_volume)
    ovol = max(0.0, min(2.0, ovol))
    dvol = max(0.0, min(2.0, dvol))

    try:
        frame_size: tuple[int, int] | None = get_video_dimensions(video)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Frame size probe failed (%s); assuming a vertical clip.", exc)
        frame_size = None

    cmd: list[str] = [
        ffmpeg_path,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video.resolve()),
    ]

    if dub is not None:
        cmd.extend(["-i", str(dub.resolve())])

    if mix_with_original and dub is not None:
        vgraph = _video_graph_to_vout(
            subtitle,
            cover_old_subs=cover_old_subs,
            video_size=frame_size,
            cover_top=cover_top,
            cover_bottom=cover_bottom,
            watermark_image=watermark_image,
            watermark_pos=watermark_pos,
        )
        agraph = build_dub_mix_filter(ovol, dvol)
        cmd.extend(
            [
                "-filter_complex",
                f"{vgraph};{agraph}",
                "-map",
                "[vout]",
                "-map",
                "[aout]",
                "-c:v",
                vcodec,
                *quality_args,
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                "-c:a",
                acodec,
                *aac_output_args(),
                "-shortest",
            ]
        )
    else:
        filter_flag, filter_value = build_video_filters(
            subtitle,
            cover_old_subs=cover_old_subs,
            video_size=frame_size,
            cover_top=cover_top,
            cover_bottom=cover_bottom,
            watermark_image=watermark_image,
            watermark_pos=watermark_pos,
        )
        cmd.extend(
            [
                filter_flag,
                filter_value,
                "-c:v",
                vcodec,
                *quality_args,
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
            ]
        )

        if filter_flag == "-filter_complex":
            cmd.extend(["-map", "[vout]"])
            if dub is not None:
                cmd.extend(["-map", "1:a:0", "-c:a", acodec, *aac_output_args(), "-shortest"])
            elif copy_audio:
                cmd.extend(["-map", "0:a?", "-c:a", "copy"])
            else:
                cmd.extend(["-map", "0:a?", "-c:a", acodec, *aac_output_args()])
        else:
            if dub is not None:
                cmd.extend(
                    [
                        "-map",
                        "0:v:0",
                        "-map",
                        "1:a:0",
                        "-c:a",
                        acodec,
                        *aac_output_args(),
                        "-shortest",
                    ]
                )
            elif copy_audio:
                cmd.extend(["-c:a", "copy"])
            else:
                cmd.extend(["-c:a", acodec])

    cmd.extend(["-n", str(destination.resolve())])

    logger.info("FFmpeg render_subtitle: %s", _safe_cmd_for_log(cmd))

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            shell=False,
        )
        deadline = time.monotonic() + 7200
        while proc.poll() is None:
            if time.monotonic() > deadline:
                proc.kill()
                proc.communicate()
                raise RenderError("FFmpeg render timed out.")
            if on_heartbeat:
                on_heartbeat()
            time.sleep(30)
        stdout, stderr = proc.communicate()
        result = subprocess.CompletedProcess(
            cmd, proc.returncode or 0, stdout, stderr
        )
    except OSError as exc:
        raise RenderError(f"Unable to execute FFmpeg for render: {exc}") from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise RenderError(
            "FFmpeg failed while rendering subtitled video "
            f"(exit {result.returncode})."
            + (f" Detail: {detail}" if detail else "")
        )

    if not destination.is_file() or destination.stat().st_size <= 0:
        raise RenderError(
            f"FFmpeg reported success but output is missing or empty: {destination}"
        )

    resolved = destination.resolve()
    logger.info("Rendered video: %s (%s bytes)", resolved, resolved.stat().st_size)
    return resolved
