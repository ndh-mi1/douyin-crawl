"""Final video render: burn ASS subtitles (and optional dubbed audio) via FFmpeg."""

from __future__ import annotations

import logging
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import config
from core.audio_mix import aac_output_args, build_dub_mix_filter
from core.errors import RenderError, VideoInputError
from core.ffmpeg_utils import require_ffmpeg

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


def build_video_filters(
    subtitle_path: Path,
    *,
    cover_old_subs: bool | None = None,
) -> tuple[str, str]:
    """
    Build FFmpeg video filter args.

    Returns:
        (mode, value) where mode is "-vf" or "-filter_complex".

    When COVER_OLD_SUBS is enabled, blur the bottom band (real boxblur),
    overlay it, then burn Vietnamese ASS — not a transparent black box.
    """
    ass = f"ass=filename='{_escaped_ass_filename(subtitle_path)}'"

    use_cover = cover_old_subs if cover_old_subs is not None else config.COVER_OLD_SUBS
    if not use_cover:
        return "-vf", ass

    ratio = max(0.05, min(0.45, float(config.COVER_BAR_HEIGHT_RATIO)))
    radius = max(1, int(config.COVER_BAR_BLUR_RADIUS))
    power = max(1, int(config.COVER_BAR_BLUR_POWER))

    # Stack moderate boxblur passes for a strong "frosted" look without
    # exceeding FFmpeg's radius < half-band-height limit on short clips.
    # Chroma plane is half height (yuv420), so keep single-pass radius small.
    passes = max(1, min(5, power // 3 or 1))
    r = max(2, min(5, radius // 4 or 4))
    blur_chain = ",".join([f"boxblur={r}:2"] * max(3, passes))
    graph = (
        f"[0:v]split[base][tmp];"
        f"[tmp]crop=iw:ih*{ratio}:0:ih-ih*{ratio},"
        f"{blur_chain}[blur];"
        f"[base][blur]overlay=0:H-h[covered];"
        f"[covered]{ass}[vout]"
    )
    return "-filter_complex", graph


def _video_graph_to_vout(
    subtitle_path: Path,
    *,
    cover_old_subs: bool | None = None,
) -> str:
    """Return a filter_complex fragment that ends with [vout]."""
    mode, value = build_video_filters(subtitle_path, cover_old_subs=cover_old_subs)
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

    vcodec = video_codec or config.OUTPUT_VIDEO_CODEC
    acodec = audio_codec or config.OUTPUT_AUDIO_CODEC
    quality = config.OUTPUT_CRF if crf is None else crf

    ovol = (
        config.DUB_ORIGINAL_VOLUME
        if original_volume is None
        else float(original_volume)
    )
    dvol = config.DUB_TTS_VOLUME if dub_volume is None else float(dub_volume)
    ovol = max(0.0, min(2.0, ovol))
    dvol = max(0.0, min(2.0, dvol))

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
        vgraph = _video_graph_to_vout(subtitle, cover_old_subs=cover_old_subs)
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
                "-crf",
                str(quality),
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
            subtitle, cover_old_subs=cover_old_subs
        )
        cmd.extend(
            [
                filter_flag,
                filter_value,
                "-c:v",
                vcodec,
                "-crf",
                str(quality),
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
