"""
Pick a video encoder that this machine can really run.

``ffmpeg -encoders`` lists every encoder the build was compiled with, including
ones whose driver or hardware is missing here, so the name alone proves
nothing: a job would only find out when the render died minutes in. Like
``core.cuda_probe`` does for Whisper, this encodes a couple of synthetic frames
first and caches the verdict, so the pipeline commits to hardware only after it
has produced a real file with it.
"""

from __future__ import annotations

import json
import logging
import subprocess
import tempfile
from pathlib import Path

import config
from core.ffmpeg_utils import require_ffmpeg

logger = logging.getLogger(__name__)

PROBE_TIMEOUT_S = 60

# Hardware H.264 encoders, best first. NVENC on an NVIDIA card is the fastest
# and the most predictable; QSV/AMF are kept as fallbacks for other machines.
HARDWARE_ENCODERS: tuple[str, ...] = ("h264_nvenc", "h264_qsv", "h264_amf")

SOFTWARE_ENCODER = "libx264"


def _cache_path() -> Path:
    return config.TEMP_DIR / "encoder_probe.json"


def _read_cache(key: str) -> str | None:
    try:
        data = json.loads(_cache_path().read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    if data.get("key") != key:
        return None
    value = data.get("encoder")
    return str(value) if isinstance(value, str) and value else None


def _write_cache(key: str, encoder: str) -> None:
    try:
        _cache_path().parent.mkdir(parents=True, exist_ok=True)
        _cache_path().write_text(
            json.dumps({"key": key, "encoder": encoder}, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:  # noqa: BLE001
        logger.debug("Could not cache encoder probe result: %s", exc)


def list_encoders() -> set[str]:
    """Names FFmpeg was built with (presence here does not mean usable)."""
    try:
        proc = subprocess.run(
            [require_ffmpeg(), "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=30,
            shell=False,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not list FFmpeg encoders (%s).", exc)
        return set()
    names: set[str] = set()
    for line in (proc.stdout or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and len(parts[0]) == 6:
            names.add(parts[1])
    return names


def encoder_quality_args(encoder: str, crf: int) -> list[str]:
    """
    Rate-control flags giving roughly the quality of ``libx264 -crf <crf>``.

    NVENC and the other hardware encoders do not accept ``-crf``; their
    equivalent is constant-quality VBR (``-rc vbr -cq``). Hardware encoders are
    less efficient per bit than x264, so the constant-quality number is kept at
    the same value rather than raised, and a slow preset is requested: the file
    grows a little, which this project happily trades for keeping the picture.
    """
    name = (encoder or "").strip().lower()
    if name == "h264_nvenc":
        return [
            "-preset", "p6",
            "-tune", "hq",
            "-rc", "vbr",
            "-cq", str(crf),
            "-b:v", "0",
            "-spatial-aq", "1",
        ]
    if name == "h264_qsv":
        # Measured on a 10 s vertical clip against a lossless reference of the
        # same filter graph: x264 crf 20 scored SSIM Y 0.9904, QSV at
        # global_quality 20 only 0.9889, and QSV at 18 reached 0.9909. Two
        # steps lower therefore buys back the quality gap, for about 29% more
        # bytes — the trade this project wants.
        return ["-global_quality", str(max(1, crf - 2)), "-preset", "slow"]
    if name == "h264_amf":
        return ["-rc", "cqp", "-qp_i", str(crf), "-qp_p", str(crf), "-quality", "quality"]
    return ["-crf", str(crf)]


def _probe_encoder(encoder: str, *, timeout_s: int) -> bool:
    """Encode a few synthetic frames; True only when a non-empty file appears."""
    ffmpeg = require_ffmpeg()
    with tempfile.TemporaryDirectory(prefix="encprobe_") as tmp:
        out = Path(tmp) / "probe.mp4"
        cmd = [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x568:rate=25:duration=0.4",
            "-c:v",
            encoder,
            *encoder_quality_args(encoder, int(config.OUTPUT_CRF)),
            "-pix_fmt",
            "yuv420p",
            "-y",
            str(out),
        ]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                shell=False,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Encoder probe %s could not run: %s", encoder, exc)
            return False
        if proc.returncode != 0:
            logger.info(
                "Encoder %s unusable here: %s",
                encoder,
                (proc.stderr or "").strip()[-200:],
            )
            return False
        return out.is_file() and out.stat().st_size > 0


def resolve_video_encoder(*, refresh: bool = False) -> str:
    """
    Return the encoder the renderer should use, falling back to ``libx264``.

    ``OUTPUT_VIDEO_ENCODER=auto`` probes the hardware encoders in order; any
    other value is honoured as an explicit choice and is not probed.
    """
    requested = (getattr(config, "OUTPUT_VIDEO_ENCODER", "auto") or "auto").strip().lower()
    if requested and requested != "auto":
        return requested

    key = f"crf-{int(config.OUTPUT_CRF)}"
    if not refresh:
        cached = _read_cache(key)
        if cached:
            return cached

    available = list_encoders()
    chosen = SOFTWARE_ENCODER
    for candidate in HARDWARE_ENCODERS:
        if candidate not in available:
            continue
        if _probe_encoder(candidate, timeout_s=PROBE_TIMEOUT_S):
            logger.info("Hardware encoder probe passed: %s", candidate)
            chosen = candidate
            break

    if chosen == SOFTWARE_ENCODER:
        logger.info("No usable hardware encoder; rendering with libx264.")
    _write_cache(key, chosen)
    return chosen
