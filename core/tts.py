"""Local Vietnamese TTS (Windows System.Speech / pyttsx3) and timeline assembly."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import config
from core.errors import TTSError
from core.ffmpeg_utils import get_media_duration, require_ffmpeg
from core.transcriber import TranscriptSegment

logger = logging.getLogger(__name__)

SynthesizeFn = Callable[[str, Path], Path]


@dataclass(frozen=True)
class DubTrackResult:
    """Dub WAV plus subtitle timings that match spoken audio."""

    path: Path
    timed_segments: list[TranscriptSegment]


def _safe_cmd_for_log(cmd: list[str]) -> str:
    return " ".join(cmd)


def _prefer_vietnamese_voice(voices: list) -> object | None:
    """Pick a Vietnamese-capable SAPI voice when available."""
    scored: list[tuple[int, object]] = []
    for voice in voices:
        blob = " ".join(
            str(x)
            for x in (
                getattr(voice, "id", ""),
                getattr(voice, "name", ""),
                getattr(voice, "languages", ""),
            )
        ).lower()
        score = 0
        if "vi-vn" in blob or "vietnam" in blob or re.search(r"\bvi\b", blob):
            score += 10
        if "an" in blob and "microsoft" in blob:
            score += 3
        if score:
            scored.append((score, voice))
    if not scored:
        return None
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[0][1]


def _map_rate_to_system_speech(rate: int | None) -> int:
    """Map approximate pyttsx3 WPM-ish rate to System.Speech Rate (-10..10)."""
    wpm = config.TTS_RATE if rate is None else int(rate)
    mapped = int(round((wpm - 175) / 25))
    return max(-10, min(10, mapped))


def _map_rate_to_espeak(rate: int | None) -> int:
    """Map WPM-ish rate to eSpeak ``-s`` (words per minute, ~80–450)."""
    wpm = config.TTS_RATE if rate is None else int(rate)
    return max(80, min(450, int(wpm)))


def find_espeak() -> str | None:
    """Return path to espeak-ng/espeak if available."""
    for name in ("espeak-ng", "espeak"):
        found = shutil.which(name)
        if found:
            return found
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    program_files_x86 = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
    for base in (program_files, program_files_x86):
        candidate = base / "eSpeak NG" / "espeak-ng.exe"
        if candidate.is_file():
            return str(candidate)
def resolve_edge_voice_and_prosody(
    voice: str | None = None,
    style: str | None = None,
    rate_override: str | None = None,
) -> tuple[str, str, str]:
    """
    Resolve Edge TTS voice ID, rate, and pitch from requested voice and style.

    Supported voices:
      - 'vi-VN-NamMinhNeural' (Male, default)
      - 'vi-VN-HoaiMyNeural' (Female)

    Supported styles:
      - 'default' / 'tu_nhien': Natural pace (+0%, +0Hz)
      - 'warm' / 'tram_am': Deep/storytelling (Male: -4Hz, -2%; Female: -2Hz, -2%)
      - 'fast' / 'soi_noi': Fast/shorts/energetic (+2Hz, +10%)
    """
    v_clean = (voice or "").strip()
    if "hoaimy" in v_clean.lower() or "female" in v_clean.lower() or "nu" in v_clean.lower():
        resolved_voice = "vi-VN-HoaiMyNeural"
        is_female = True
    else:
        resolved_voice = "vi-VN-NamMinhNeural"
        is_female = False

    s_clean = (style or "").strip().lower()
    if s_clean in {"warm", "tram_am", "tram", "ke_chuyen"}:
        base_pitch = "-2Hz" if is_female else "-4Hz"
        base_rate = "-2%"
    elif s_clean in {"fast", "soi_noi", "nhanh", "tin_tuc"}:
        base_pitch = "+2Hz"
        base_rate = "+10%"
    else:
        base_pitch = "+0Hz"
        base_rate = "+0%"

    final_rate = rate_override.strip() if (rate_override and rate_override.strip()) else base_rate
    final_pitch = base_pitch
    return resolved_voice, final_rate, final_pitch


def find_piper_model() -> Path | None:
    """Return Piper ONNX model path if a Vietnamese voice file exists."""
    candidates: list[Path] = []
    raw = (config.TTS_PIPER_MODEL or "").strip()
    if raw:
        candidates.append(Path(raw).expanduser())
    piper_dir = config.MODELS_DIR / "piper"
    # Prefer medium quality when present (clearer than 16 kHz low).
    candidates.extend(
        [
            piper_dir / "vi_VN-vais1000-medium.onnx",
            piper_dir / "vi_VN-25hours_single-low.onnx",
        ]
    )
    seen: set[Path] = set()
    for path in candidates:
        try:
            resolved = path.resolve()
        except OSError:
            continue
        if resolved in seen:
            continue
        seen.add(resolved)
        if resolved.is_file():
            return resolved
    return None


def _wav_sample_rate(path: Path) -> int | None:
    """Read sample rate from a WAV header, or None if unreadable."""
    import wave

    try:
        with wave.open(str(path), "rb") as wav_file:
            rate = int(wav_file.getframerate())
    except Exception:  # noqa: BLE001 — invalid/truncated WAV is common in tests
        return None
    return rate if rate > 0 else None


def resolve_tts_backend() -> str:
    """
    Resolve effective TTS backend.

    ``edge`` (default) uses Microsoft Edge neural TTS (network).
    ``auto`` prefers edge when installed, else Piper → eSpeak → System.Speech → pyttsx3.
    """
    backend = (config.TTS_BACKEND or "edge").strip().lower()
    if backend in {"edge", "edge-tts", "edge_tts"}:
        return "edge"
    if backend in {"piper"}:
        return "piper"
    if backend in {"espeak", "espeak-ng"}:
        return "espeak"
    if backend in {"system_speech", "system", "sapi_dotnet"}:
        return "system_speech"
    if backend in {"pyttsx3", "pyttsx"}:
        return "pyttsx3"
    # auto
    try:
        import edge_tts  # noqa: F401

        return "edge"
    except ImportError:
        pass
    if find_piper_model() is not None:
        return "piper"
    if find_espeak():
        return "espeak"
    if sys.platform.startswith("win"):
        return "system_speech"
    return "pyttsx3"


def _ffmpeg_to_wav(src: Path, dest: Path) -> Path:
    """Convert an audio file to PCM WAV via FFmpeg."""
    if dest.exists():
        dest.unlink()
    ffmpeg = require_ffmpeg()
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(src.resolve()),
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        str(dest.resolve()),
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=300,
            shell=False,
        )
    except OSError as exc:
        raise TTSError(f"Unable to execute FFmpeg for TTS convert: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise TTSError("FFmpeg TTS convert timed out.") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise TTSError(
            f"FFmpeg failed converting TTS audio (exit {result.returncode})."
            + (f" Detail: {detail}" if detail else "")
        )
    if not dest.is_file() or dest.stat().st_size <= 0:
        raise TTSError(f"Converted WAV missing or empty: {dest}")
    return dest.resolve()


def _write_silent_wav(
    dest: Path,
    *,
    duration: float = 0.35,
    sample_rate: int = 24000,
) -> Path:
    """Write a short silent mono WAV (used when Edge TTS skips a failed line)."""
    if dest.exists():
        dest.unlink()
    dest.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = require_ffmpeg()
    dur = max(0.05, float(duration))
    rate = max(8000, int(sample_rate))
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-t",
        f"{dur:.3f}",
        "-i",
        f"anullsrc=r={rate}:cl=mono",
        "-ac",
        "1",
        "-c:a",
        "pcm_s16le",
        str(dest.resolve()),
    ]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
        shell=False,
    )
    if result.returncode != 0 or not dest.is_file():
        raise TTSError(
            f"Unable to write silent WAV placeholder: {dest}"
            + (f" ({(result.stderr or '').strip()})" if result.stderr else "")
        )
    return dest.resolve()


def _synthesize_edge_batch(
    items: list[tuple[str, Path]],
    *,
    voice: str | None = None,
    rate: str | None = None,
    pitch: str | None = None,
) -> None:
    """Synthesize utterances with Microsoft Edge neural TTS (network, free)."""
    if not items:
        return
    try:
        import edge_tts
    except ImportError as exc:
        raise TTSError(
            "edge-tts is not installed. Install with: pip install edge-tts"
        ) from exc

    import asyncio

    voice_id = (voice or config.TTS_EDGE_VOICE or "vi-VN-NamMinhNeural").strip()
    edge_rate = (rate or config.TTS_EDGE_RATE or "+0%").strip() or "+0%"
    edge_pitch = (pitch or config.TTS_EDGE_PITCH or "+0Hz").strip() or "+0Hz"
    logger.info(
        "Edge TTS batch: %s utterances (voice=%s rate=%s pitch=%s)",
        len(items),
        voice_id,
        edge_rate,
        edge_pitch,
    )

    fallback_voice = (
        getattr(config, "TTS_EDGE_VOICE_FALLBACK", "") or ""
    ).strip() or "vi-VN-HoaiMyNeural"

    # Edge sometimes answers "No audio was received" for one specific sentence.
    # Retrying the same request rarely helps; dropping the rate/pitch prosody or
    # switching voice usually does, so a silent clip is the last resort.
    attempts: list[tuple[str, str, str]] = [
        (voice_id, edge_rate, edge_pitch),
        (voice_id, edge_rate, edge_pitch),
        (voice_id, "+0%", "+0Hz"),
    ]
    if fallback_voice.lower() != voice_id.lower():
        attempts.append((fallback_voice, "+0%", "+0Hz"))

    attempt_timeout = max(
        5.0, float(getattr(config, "TTS_EDGE_ATTEMPT_TIMEOUT_S", 25.0))
    )

    async def _run_one(text: str, destination: Path) -> None:
        if destination.exists():
            destination.unlink()
        destination.parent.mkdir(parents=True, exist_ok=True)
        mp3_path = destination.with_suffix(".mp3")
        preview = (text[:60] + "…") if len(text) > 60 else text

        saved = False
        for index, (try_voice, try_rate, try_pitch) in enumerate(attempts):
            if mp3_path.exists():
                mp3_path.unlink()
            try:
                communicate = edge_tts.Communicate(
                    text,
                    try_voice,
                    rate=try_rate,
                    pitch=try_pitch,
                )
                await asyncio.wait_for(
                    communicate.save(str(mp3_path.resolve())),
                    timeout=attempt_timeout,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Edge TTS attempt %s/%s failed (voice=%s rate=%s) for %r: %s",
                    index + 1,
                    len(attempts),
                    try_voice,
                    try_rate,
                    preview,
                    exc or type(exc).__name__,
                )
                await asyncio.sleep(0.8 * (index + 1))
                continue
            if mp3_path.is_file() and mp3_path.stat().st_size > 0:
                if index:
                    logger.info(
                        "Edge TTS recovered on attempt %s (voice=%s rate=%s) for %r",
                        index + 1,
                        try_voice,
                        try_rate,
                        preview,
                    )
                saved = True
                break
            logger.warning(
                "Edge TTS attempt %s produced empty MP3 for %r", index + 1, preview
            )

        if not saved:
            logger.error(
                "Edge TTS gave up after %s attempts for %r; writing silence",
                len(attempts),
                preview,
            )
            if mp3_path.exists():
                mp3_path.unlink()
            _write_silent_wav(destination, duration=0.35, sample_rate=24000)
            return
        try:
            _ffmpeg_to_wav(mp3_path, destination)
        finally:
            if mp3_path.exists():
                mp3_path.unlink()

    concurrency = max(1, int(getattr(config, "TTS_EDGE_CONCURRENCY", 4)))

    async def _run_all() -> None:
        # A few sentences at a time. Edge is a free service, so the limit stays
        # small; each utterance still writes its own file, and the caller keeps
        # the original `items` order, so the timeline cannot be reshuffled.
        if concurrency <= 1 or len(items) <= 1:
            for text, destination in items:
                await _run_one(text, destination)
            return

        gate = asyncio.Semaphore(concurrency)

        async def _guarded(text: str, destination: Path) -> None:
            async with gate:
                await _run_one(text, destination)

        results = await asyncio.gather(
            *(_guarded(text, dest) for text, dest in items),
            return_exceptions=True,
        )
        for outcome in results:
            if isinstance(outcome, BaseException):
                raise outcome

    try:
        asyncio.run(_run_all())
    except TTSError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise TTSError(f"Edge TTS batch failed: {exc}") from exc

    missing = [
        str(path) for _, path in items if not path.is_file() or path.stat().st_size <= 0
    ]
    if missing:
        raise TTSError(
            "Edge TTS reported success but WAV(s) missing/empty: "
            + "; ".join(missing[:5])
        )


def _synthesize_piper_batch(
    items: list[tuple[str, Path]],
    *,
    model_path: Path | None = None,
) -> None:
    """Synthesize utterances with Piper ONNX (offline neural TTS)."""
    if not items:
        return
    model = model_path or find_piper_model()
    if model is None:
        raise TTSError(
            "Piper model not found. Place vi_VN-*.onnx under models/piper/ "
            "or set TTS_PIPER_MODEL."
        )
    try:
        from piper import PiperVoice
    except ImportError as exc:
        raise TTSError(
            "piper-tts is not installed. Install with: pip install piper-tts"
        ) from exc

    import wave

    logger.info("Piper TTS batch: %s utterances (model=%s)", len(items), model.name)
    try:
        voice = PiperVoice.load(str(model))
    except Exception as exc:  # noqa: BLE001
        raise TTSError(f"Failed to load Piper model '{model}': {exc}") from exc

    for text, destination in items:
        if destination.exists():
            destination.unlink()
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            with wave.open(str(destination.resolve()), "wb") as wav_file:
                voice.synthesize_wav(text, wav_file)
        except Exception as exc:  # noqa: BLE001
            raise TTSError(f"Piper synthesis failed: {exc}") from exc
        if not destination.is_file() or destination.stat().st_size <= 0:
            raise TTSError(f"Piper produced empty WAV: {destination}")


def _use_system_speech() -> bool:
    return resolve_tts_backend() == "system_speech"


def _synthesize_espeak_batch(
    items: list[tuple[str, Path]],
    *,
    rate: int | None = None,
    voice: str | None = None,
) -> None:
    """Synthesize utterances with eSpeak NG (offline, supports Vietnamese)."""
    if not items:
        return
    exe = find_espeak()
    if not exe:
        raise TTSError(
            "eSpeak NG was not found. Install with: "
            "winget install eSpeak-NG.eSpeak-NG"
        )
    voice_id = (voice or config.TTS_ESPEAK_VOICE or "vi").strip() or "vi"
    speed = _map_rate_to_espeak(rate)
    logger.info(
        "eSpeak TTS batch: %s utterances (voice=%s speed=%s)",
        len(items),
        voice_id,
        speed,
    )
    for text, destination in items:
        if destination.exists():
            destination.unlink()
        destination.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            exe,
            "-v",
            voice_id,
            "-s",
            str(speed),
            "-w",
            str(destination.resolve()),
            text,
        ]
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
                shell=False,
            )
        except OSError as exc:
            raise TTSError(f"Unable to run eSpeak: {exc}") from exc
        except subprocess.TimeoutExpired as exc:
            raise TTSError("eSpeak TTS timed out.") from exc
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            raise TTSError(
                f"eSpeak failed (exit {result.returncode})."
                + (f" Detail: {detail}" if detail else "")
            )
        if not destination.is_file() or destination.stat().st_size <= 0:
            raise TTSError(f"eSpeak produced empty WAV: {destination}")


def _synthesize_windows_speech_batch(
    items: list[tuple[str, Path]],
    *,
    rate: int | None = None,
) -> None:
    """
    Synthesize many utterances via one PowerShell System.Speech process.

    More reliable on Windows than repeatedly init'ing pyttsx3/COM.
    """
    if not items:
        return
    if not sys.platform.startswith("win"):
        raise TTSError("System.Speech backend is only available on Windows.")

    work = items[0][1].parent
    work.mkdir(parents=True, exist_ok=True)
    jobs_path = work / "_tts_jobs.json"
    script_path = work / "_tts_batch.ps1"
    payload = [{"text": text, "path": str(path.resolve())} for text, path in items]
    jobs_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    script_path.write_text(
        "\n".join(
            [
                "param([Parameter(Mandatory=$true)][string]$JobsFile, [int]$Rate = 0)",
                "Add-Type -AssemblyName System.Speech",
                "$jobs = Get-Content -Raw -Encoding UTF8 $JobsFile | ConvertFrom-Json",
                "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer",
                "$synth.Rate = $Rate",
                "$vi = $synth.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'vi*' } | Select-Object -First 1",
                "if ($null -ne $vi) { $synth.SelectVoice($vi.VoiceInfo.Name) }",
                "foreach ($job in $jobs) {",
                "  $path = [string]$job.path",
                "  $text = [string]$job.text",
                "  if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Force }",
                "  $synth.SetOutputToWaveFile($path)",
                "  $synth.Speak($text)",
                "  $synth.SetOutputToNull()",
                "}",
                "$synth.Dispose()",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    mapped = _map_rate_to_system_speech(rate)
    cmd = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script_path.resolve()),
        "-JobsFile",
        str(jobs_path.resolve()),
        "-Rate",
        str(mapped),
    ]
    logger.info(
        "System.Speech TTS batch: %s utterances (rate=%s)",
        len(items),
        mapped,
    )
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=max(120, 15 * len(items)),
            shell=False,
        )
    except OSError as exc:
        raise TTSError(f"Unable to run PowerShell System.Speech: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise TTSError("System.Speech TTS batch timed out.") from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise TTSError(
            f"System.Speech TTS failed (exit {result.returncode})."
            + (f" Detail: {detail}" if detail else "")
        )

    missing = [str(path) for _, path in items if not path.is_file() or path.stat().st_size <= 0]
    if missing:
        raise TTSError(
            "System.Speech reported success but WAV(s) missing/empty: "
            + "; ".join(missing[:5])
        )


def _init_engine(*, rate: int | None = None, voice_id: str | None = None):
    try:
        import pyttsx3
    except ImportError as exc:
        raise TTSError(
            "pyttsx3 is not installed. Install with: pip install pyttsx3"
        ) from exc

    try:
        engine = pyttsx3.init()
    except Exception as exc:  # noqa: BLE001 — SAPI init can raise varied COM errors
        raise TTSError(f"Failed to initialize local TTS engine: {exc}") from exc

    target_rate = config.TTS_RATE if rate is None else rate
    try:
        engine.setProperty("rate", int(target_rate))
    except Exception as exc:  # noqa: BLE001
        raise TTSError(f"Unable to set TTS rate={target_rate}: {exc}") from exc

    voices = engine.getProperty("voices") or []
    chosen_id = (voice_id if voice_id is not None else config.TTS_VOICE_ID) or ""
    if chosen_id:
        matched = next(
            (v for v in voices if str(getattr(v, "id", "")) == chosen_id),
            None,
        )
        if matched is None:
            raise TTSError(
                f"TTS_VOICE_ID not found among installed voices: {chosen_id!r}"
            )
        engine.setProperty("voice", matched.id)
    else:
        preferred = _prefer_vietnamese_voice(list(voices))
        if preferred is not None:
            engine.setProperty("voice", preferred.id)
            logger.info(
                "Selected TTS voice: %s",
                getattr(preferred, "name", preferred.id),
            )
        else:
            logger.warning(
                "No Vietnamese SAPI voice detected; using system default voice. "
                "Install a Vietnamese voice or set TTS_VOICE_ID."
            )
    return engine


def synthesize_utterance(
    text: str,
    output_path: str | Path,
    *,
    rate: int | None = None,
    voice_id: str | None = None,
    engine: object | None = None,
) -> Path:
    """
    Synthesize a single utterance to a WAV file.

    Default backend is Microsoft Edge neural TTS (``vi-VN-NamMinhNeural``).
    Offline alternatives: Piper / eSpeak / System.Speech / pyttsx3.
    """
    cleaned = (text or "").strip()
    if not cleaned:
        raise TTSError("Cannot synthesize empty text.")

    destination = Path(output_path).expanduser()
    if destination.exists():
        raise TTSError(
            f"Refusing to overwrite existing file: {destination.resolve()}"
        )
    if destination.suffix.lower() != ".wav":
        raise TTSError(
            f"TTS output must use a .wav extension, got: {destination.suffix or '(none)'}"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)

    backend = resolve_tts_backend()
    if engine is None and backend == "edge":
        _synthesize_edge_batch([(cleaned, destination)])
        return destination.resolve()
    if engine is None and backend == "piper":
        _synthesize_piper_batch([(cleaned, destination)])
        return destination.resolve()
    if engine is None and backend == "espeak":
        _synthesize_espeak_batch([(cleaned, destination)], rate=rate)
        return destination.resolve()
    if engine is None and backend == "system_speech":
        _synthesize_windows_speech_batch([(cleaned, destination)], rate=rate)
        return destination.resolve()

    owns_engine = engine is None
    eng = engine if engine is not None else _init_engine(rate=rate, voice_id=voice_id)
    try:
        eng.save_to_file(cleaned, str(destination.resolve()))
        eng.runAndWait()
    except TTSError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise TTSError(f"TTS synthesis failed: {exc}") from exc
    finally:
        if owns_engine:
            try:
                eng.stop()
            except Exception:  # noqa: BLE001
                pass

    if not destination.is_file() or destination.stat().st_size <= 0:
        raise TTSError(
            f"TTS reported success but output is missing or empty: {destination}"
        )
    return destination.resolve()


def _atempo_filters(speed: float) -> str:
    """Build chained atempo filters (each factor must be in [0.5, 2.0])."""
    if speed <= 0:
        raise TTSError(f"Invalid tempo speed: {speed}")
    factors: list[float] = []
    remaining = speed
    while remaining > 2.0 + 1e-9:
        factors.append(2.0)
        remaining /= 2.0
    while remaining < 0.5 - 1e-9:
        factors.append(0.5)
        remaining /= 0.5
    factors.append(max(0.5, min(2.0, remaining)))
    return ",".join(f"atempo={f:.6f}" for f in factors)


def _apply_atempo(src: Path, dest: Path, speed: float) -> Path:
    """Speed-adjust a clip with FFmpeg atempo (speed > 1 shortens duration)."""
    if speed <= 1.02:
        shutil.copy2(src, dest)
        return dest.resolve()

    ffmpeg = require_ffmpeg()
    filt = _atempo_filters(speed)
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src.resolve()),
        "-af",
        filt,
        "-n",
        str(dest.resolve()),
    ]
    logger.info("FFmpeg tempo TTS clip: %s", _safe_cmd_for_log(cmd))
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=600,
            shell=False,
        )
    except OSError as exc:
        raise TTSError(f"Unable to execute FFmpeg for TTS tempo: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise TTSError("FFmpeg TTS tempo timed out.") from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise TTSError(
            f"FFmpeg failed while fitting TTS clip (exit {result.returncode})."
            + (f" Detail: {detail}" if detail else "")
        )
    if not dest.is_file() or dest.stat().st_size <= 0:
        raise TTSError(f"Tempo-adjusted clip missing or empty: {dest}")
    return dest.resolve()


def _fit_clip_to_slot(
    src: Path,
    dest: Path,
    slot_seconds: float,
    *,
    max_tempo: float,
) -> Path:
    """Copy or mildly speed-adjust a clip toward ``slot_seconds`` (legacy helper)."""
    duration = get_media_duration(src)
    if duration <= 0:
        shutil.copy2(src, dest)
        return dest.resolve()

    if duration <= slot_seconds * 1.02 or slot_seconds <= 0.05:
        shutil.copy2(src, dest)
        return dest.resolve()

    speed = duration / max(slot_seconds, 0.05)
    speed = min(max(speed, 1.0), max(1.0, max_tempo))
    return _apply_atempo(src, dest, speed)


def _schedule_natural_clips(
    items: list[tuple[TranscriptSegment, Path, Path]],
    *,
    total_duration: float,
    max_tempo: float,
) -> list[tuple[float, float, Path]]:
    """
    Place TTS clips near subtitle starts without chopping words.

    Prefer natural speaking rate. Spill into gaps before the next segment.
    Only apply mild ``atempo`` (capped by ``max_tempo``). If still too long,
    allow overflow so speech stays complete instead of chipmunk/garble.

    Returns ``(start, end, fitted_wav)`` for each clip (end = start + duration).
    """
    placed: list[tuple[float, float, Path]] = []
    cursor_end = 0.0
    pad = 0.04
    n = len(items)
    backlog_cap = float(getattr(config, "TTS_MAX_TEMPO_BACKLOG", 1.35))
    max_pull_early = max(0.0, float(getattr(config, "TTS_MAX_PULL_EARLY_S", 0.6)))

    for index, (seg, raw_path, fit_path) in enumerate(items):
        if fit_path.exists():
            fit_path.unlink()

        dur = get_media_duration(raw_path)
        preferred_start = float(seg.start)
        next_start = (
            float(items[index + 1][0].start) if index + 1 < n else float(total_duration)
        )
        hard_end = max(next_start - pad, preferred_start + 0.05)
        earliest = cursor_end
        # Pulling a line earlier is only allowed by a hair. Without this floor a
        # long silence lets a line start dozens of seconds before it is spoken.
        floor_start = max(earliest, preferred_start - max_pull_early)
        # How far the spoken timeline has drifted past the original ZH cue.
        backlog = max(0.0, earliest - preferred_start)
        # Raise tempo as backlog grows so a run of back-to-back cues can catch
        # up. A gentler ramp let the dub drift ~5 s behind on long dialogue.
        boost = min(0.3, backlog * 0.2) if backlog > 0.2 else 0.0
        eff_max = min(backlog_cap, max(float(max_tempo), float(max_tempo) + boost))

        if dur <= 0:
            shutil.copy2(raw_path, fit_path)
            start = max(preferred_start, earliest)
            end = start + 0.05
            placed.append((start, end, fit_path.resolve()))
            cursor_end = end + pad
            continue

        start = max(preferred_start, earliest)
        window = hard_end - start

        # Enough room at preferred (or delayed) start — keep natural pace.
        if window >= dur * 0.98:
            fitted = _apply_atempo(raw_path, fit_path, 1.0)
            audio_end = start + get_media_duration(fitted)
        else:
            # Pull earlier into the gap after the previous utterance.
            pull_window = hard_end - floor_start
            if pull_window >= dur * 0.98 and floor_start < preferred_start:
                start = floor_start
                fitted = _apply_atempo(raw_path, fit_path, 1.0)
                audio_end = start + get_media_duration(fitted)
            else:
                # Mild speed-up only; never exceed eff_max (prefer overflow).
                start = floor_start if pull_window >= window else start
                usable = max(hard_end - start, 0.05)
                needed = dur / usable
                speed = min(max(needed, 1.0), max(1.0, eff_max))
                fitted = _apply_atempo(raw_path, fit_path, speed)
                audio_end = start + get_media_duration(fitted)
                if needed > eff_max + 0.02:
                    logger.warning(
                        "TTS segment %s overflows slot (need %.2fx, cap %.2fx, "
                        "backlog=%.2fs); keeping full speech for intelligibility.",
                        index,
                        needed,
                        eff_max,
                        backlog,
                    )

        # Subtitle end matches spoken audio (clamped to media length). A backlog
        # can push the last cue past the end of the clip; clamping only the end
        # then yields end < start and the ASS writer rejects the whole file.
        limit = float(total_duration)
        start = min(start, max(0.0, limit - 0.05))
        end = min(audio_end, limit)
        if end <= start:
            end = start + 0.05
        placed.append((start, end, fitted))
        cursor_end = audio_end + pad
        logger.info(
            "TTS segment %s @ %.2f–%.2f (audio %.2f–%.2f) → %s",
            index,
            seg.start,
            seg.end,
            start,
            end,
            fitted.name,
        )

    return placed


def _assemble_timeline(
    clips: list[tuple[float, Path]],
    output_path: Path,
    total_duration: float,
    *,
    sample_rate: int,
) -> Path:
    """Place delayed mono clips on a silent bed of `total_duration` seconds."""
    if total_duration <= 0:
        raise TTSError(f"Invalid total_duration for dub track: {total_duration}")

    ffmpeg = require_ffmpeg()
    cmd: list[str] = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-t",
        f"{total_duration:.3f}",
        "-i",
        f"anullsrc=r={sample_rate}:cl=mono",
    ]
    for _, clip in clips:
        cmd.extend(["-i", str(clip.resolve())])

    parts: list[str] = []
    mix_labels = ["[0:a]"]
    for index, (start, _) in enumerate(clips, start=1):
        delay_ms = max(0, int(round(start * 1000)))
        label = f"a{index}"
        parts.append(f"[{index}:a]adelay={delay_ms}[{label}];")
        mix_labels.append(f"[{label}]")

    n = 1 + len(clips)
    graph = (
        "".join(parts)
        + "".join(mix_labels)
        + f"amix=inputs={n}:duration=first:dropout_transition=0:normalize=0[aout]"
    )
    cmd.extend(
        [
            "-filter_complex",
            graph,
            "-map",
            "[aout]",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-c:a",
            "pcm_s16le",
            "-n",
            str(output_path.resolve()),
        ]
    )
    logger.info("FFmpeg assemble dub timeline: %s", _safe_cmd_for_log(cmd))
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=1800,
            shell=False,
        )
    except OSError as exc:
        raise TTSError(f"Unable to execute FFmpeg for dub timeline: {exc}") from exc
    except subprocess.TimeoutExpired as exc:
        raise TTSError("FFmpeg dub timeline timed out.") from exc

    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise TTSError(
            f"FFmpeg failed while assembling dub track (exit {result.returncode})."
            + (f" Detail: {detail}" if detail else "")
        )
    if not output_path.is_file() or output_path.stat().st_size <= 0:
        raise TTSError(f"Dub track missing or empty: {output_path}")
    return output_path.resolve()


def build_dub_track(
    segments: list[TranscriptSegment],
    output_path: str | Path,
    *,
    work_dir: str | Path | None = None,
    total_duration: float | None = None,
    synthesize: SynthesizeFn | None = None,
    sample_rate: int | None = None,
    max_tempo: float | None = None,
    edge_rate: str | None = None,
    voice: str | None = None,
    edge_pitch: str | None = None,
) -> DubTrackResult:
    """
    Synthesize Vietnamese speech per translated segment and build one WAV timeline.

    Timing prefers each segment's `start`, keeps natural speaking rate, spills into
    gaps before the next line, and only mildly speeds up (capped by `TTS_MAX_TEMPO`).
    Returns the dub WAV plus ``timed_segments`` whose start/end match spoken audio
    (use these for ASS so subtitles stay in sync with the voice).
    """
    destination = Path(output_path).expanduser()
    if destination.exists():
        raise TTSError(
            f"Refusing to overwrite existing file: {destination.resolve()}"
        )
    if destination.suffix.lower() != ".wav":
        raise TTSError(
            f"Dub track must use a .wav extension, got: {destination.suffix or '(none)'}"
        )

    usable = [
        seg
        for seg in segments
        if (seg.translation or "").strip() and seg.end > seg.start
    ]
    if not usable:
        raise TTSError(
            "No translated segments available for TTS "
            "(need non-empty `translation` and end > start)."
        )

    end_bound = max(seg.end for seg in usable)
    duration = float(total_duration) if total_duration is not None else end_bound + 0.25
    if duration < end_bound:
        duration = end_bound + 0.05

    destination.parent.mkdir(parents=True, exist_ok=True)
    scratch = Path(work_dir).expanduser() if work_dir else destination.parent / (
        destination.stem + "_clips"
    )
    scratch.mkdir(parents=True, exist_ok=True)

    tempo_cap = max_tempo if max_tempo is not None else config.TTS_MAX_TEMPO

    raw_targets: list[tuple[str, Path, TranscriptSegment, Path]] = []
    for index, seg in enumerate(usable):
        raw_path = scratch / f"utt_{index:04d}_raw.wav"
        fit_path = scratch / f"utt_{index:04d}_fit.wav"
        for path in (raw_path, fit_path):
            if path.exists():
                path.unlink()
        text = (seg.translation or "").strip()
        raw_targets.append((text, raw_path, seg, fit_path))

    if synthesize is None and resolve_tts_backend() == "edge":
        _synthesize_edge_batch(
            [(text, raw) for text, raw, _, _ in raw_targets],
            voice=voice,
            rate=edge_rate,
            pitch=edge_pitch,
        )
    elif synthesize is None and resolve_tts_backend() == "piper":
        _synthesize_piper_batch([(text, raw) for text, raw, _, _ in raw_targets])
    elif synthesize is None and resolve_tts_backend() == "espeak":
        _synthesize_espeak_batch([(text, raw) for text, raw, _, _ in raw_targets])
    elif synthesize is None and resolve_tts_backend() == "system_speech":
        _synthesize_windows_speech_batch(
            [(text, raw) for text, raw, _, _ in raw_targets]
        )
    else:
        shared_engine = None
        if synthesize is None:
            shared_engine = _init_engine()
            synth: SynthesizeFn = (
                lambda text, path, _eng=shared_engine: synthesize_utterance(
                    text, path, engine=_eng
                )
            )
        else:
            synth = synthesize
        try:
            for text, raw_path, _, _ in raw_targets:
                synth(text, raw_path)
        finally:
            if shared_engine is not None:
                try:
                    shared_engine.stop()
                except Exception:  # noqa: BLE001
                    pass

    if sample_rate is not None and int(sample_rate) > 0:
        rate = int(sample_rate)
    elif int(config.TTS_SAMPLE_RATE or 0) > 0:
        rate = int(config.TTS_SAMPLE_RATE)
    else:
        rate = _wav_sample_rate(raw_targets[0][1]) or 22050

    schedule_items = [(seg, raw, fit) for _, raw, seg, fit in raw_targets]
    placed = _schedule_natural_clips(
        schedule_items,
        total_duration=duration,
        max_tempo=float(tempo_cap),
    )

    assemble_clips = [(start, path) for start, _end, path in placed]
    dub_path = _assemble_timeline(
        assemble_clips,
        destination,
        duration,
        sample_rate=int(rate),
    )

    timed: list[TranscriptSegment] = []
    for (text, _raw, seg, _fit), (start, end, _path) in zip(
        raw_targets, placed, strict=True
    ):
        timed.append(
            TranscriptSegment(
                start=float(start),
                end=float(end),
                text=seg.text,
                translation=text,
            )
        )

    return DubTrackResult(path=dub_path, timed_segments=timed)
