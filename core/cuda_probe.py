"""
Verify that CUDA can actually run a Whisper decode before ASR commits to it.

``ctranslate2.get_cuda_device_count()`` only reports that a device exists. On
some Windows setups the model loads on CUDA and then the decode blocks forever
with 0% CPU, which looks like a hung job. The probe runs a tiny decode in a
throwaway process so a hang costs a timeout instead of the whole job, and the
verdict is cached per ctranslate2 version.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from pathlib import Path

import config

logger = logging.getLogger(__name__)

PROBE_TIMEOUT_S = 90


def _cache_path() -> Path:
    return config.TEMP_DIR / "cuda_probe.json"


def _probe_key() -> str:
    try:
        import ctranslate2

        return f"ct2-{ctranslate2.__version__}"
    except Exception:  # noqa: BLE001
        return "ct2-unknown"


def _read_cache(key: str) -> bool | None:
    try:
        data = json.loads(_cache_path().read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    if data.get("key") != key:
        return None
    value = data.get("cuda_usable")
    return bool(value) if isinstance(value, bool) else None


def _write_cache(key: str, usable: bool) -> None:
    try:
        _cache_path().parent.mkdir(parents=True, exist_ok=True)
        _cache_path().write_text(
            json.dumps({"key": key, "cuda_usable": usable}, indent=2),
            encoding="utf-8",
        )
    except Exception as exc:  # noqa: BLE001
        logger.debug("Could not cache CUDA probe result: %s", exc)


def _run_probe(timeout_s: int) -> bool:
    cmd = [sys.executable, "-m", "core.cuda_probe"]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(config.PROJECT_ROOT),
            capture_output=True,
            text=True,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired:
        logger.warning(
            "CUDA probe timed out after %ss; Whisper will use CPU.", timeout_s
        )
        return False
    except Exception as exc:  # noqa: BLE001
        logger.warning("CUDA probe could not start (%s); Whisper will use CPU.", exc)
        return False

    if proc.returncode == 0 and "CUDA_PROBE_OK" in (proc.stdout or ""):
        logger.info("CUDA probe passed; Whisper may use GPU.")
        return True

    logger.warning(
        "CUDA probe failed (rc=%s); Whisper will use CPU. %s",
        proc.returncode,
        (proc.stderr or "").strip()[-300:],
    )
    return False


def cuda_usable(*, timeout_s: int = PROBE_TIMEOUT_S, refresh: bool = False) -> bool:
    """Return True when a real CUDA decode succeeded (cached across runs)."""
    key = _probe_key()
    if not refresh:
        cached = _read_cache(key)
        if cached is not None:
            return cached
    usable = _run_probe(timeout_s)
    _write_cache(key, usable)
    return usable


def _main() -> int:
    import numpy as np
    from faster_whisper import WhisperModel

    model = WhisperModel("tiny", device="cuda", compute_type="float16")
    segments, _info = model.transcribe(
        np.zeros(16000, dtype=np.float32),
        language="zh",
        vad_filter=False,
        beam_size=1,
    )
    list(segments)
    print("CUDA_PROBE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
