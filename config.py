"""Application configuration (env-overridable defaults)."""

from __future__ import annotations

import os
from pathlib import Path

# Project roots
PROJECT_ROOT = Path(__file__).resolve().parent
INPUT_DIR = PROJECT_ROOT / "input"
OUTPUT_DIR = PROJECT_ROOT / "output"
TEMP_DIR = PROJECT_ROOT / "temp"
LOGS_DIR = PROJECT_ROOT / "logs"
MODELS_DIR = PROJECT_ROOT / "models"
JOBS_DIR = TEMP_DIR / "jobs"

SUPPORTED_VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".mkv", ".webm"})

# Whisper / speech-to-text (medium+ recommended for readable Chinese subs)
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "medium")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "auto")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "float16")
WHISPER_BEAM_SIZE = int(os.getenv("WHISPER_BEAM_SIZE", "5"))
WHISPER_VAD_FILTER = os.getenv("WHISPER_VAD_FILTER", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}
# Helps Mandarin dialogue ASR; override via env if needed.
WHISPER_INITIAL_PROMPT = os.getenv(
    "WHISPER_INITIAL_PROMPT",
    "以下是普通话对话的字幕。",
).strip()
# Translate backend: auto | mymemory | google | argos
# auto/google: try Google → MyMemory → Argos. Default mymemory (free network).
TRANSLATE_BACKEND = os.getenv("TRANSLATE_BACKEND", "mymemory").strip().lower()
# 0 = translate each cue independently (avoids Argos chunk mis-alignment).
TRANSLATE_CHUNK_CHARS = int(os.getenv("TRANSLATE_CHUNK_CHARS", "0"))
# Optional JSON object {"中文": "tiếng Việt"} applied via mask/restore around MT.
TRANSLATE_GLOSSARY_JSON = os.getenv("TRANSLATE_GLOSSARY_JSON", "").strip()
# Built-in glossary for names/terms (overridden/extended by JSON env).
TRANSLATE_GLOSSARY_DEFAULT = {
    "陆总总": "Tổng Lục",
    "陆总": "Tổng Lục",
    "苏软软": "Tô Nhuyễn Nhuyễn",
    "糖醋喜鸡": "gà chua ngọt",
    "糖醋鸡": "gà chua ngọt",
    "小米椒": "ớt hiểm",
    "提鲜": "để tăng vị",
    "冰敷": "chườm đá",
    "消肿": "giảm sưng",
    "入味": "đậm đà",
    "菜谱": "công thức",
    "调料": "gia vị",
}

# Translation
SOURCE_LANGUAGE = os.getenv("SOURCE_LANGUAGE", "zh")
TARGET_LANGUAGE = os.getenv("TARGET_LANGUAGE", "vi")

# Subtitles
SUBTITLE_FONT = os.getenv("SUBTITLE_FONT", "Arial")
SUBTITLE_FONT_SIZE = int(os.getenv("SUBTITLE_FONT_SIZE", "42"))
SUBTITLE_MARGIN_V = int(os.getenv("SUBTITLE_MARGIN_V", "48"))
SUBTITLE_OUTLINE = int(os.getenv("SUBTITLE_OUTLINE", "4"))
SUBTITLE_ALIGNMENT = int(os.getenv("SUBTITLE_ALIGNMENT", "2"))
MAX_CHARS_PER_LINE = int(os.getenv("MAX_CHARS_PER_LINE", "36"))

# Cover burned-in (original) subtitles with a bottom bar before burning VI ASS
COVER_OLD_SUBS = os.getenv("COVER_OLD_SUBS", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}
COVER_BAR_HEIGHT_RATIO = float(os.getenv("COVER_BAR_HEIGHT_RATIO", "0.11"))
# Real Gaussian-ish blur strength for the bottom band (not a transparent black box).
COVER_BAR_BLUR_RADIUS = int(os.getenv("COVER_BAR_BLUR_RADIUS", "24"))
COVER_BAR_BLUR_POWER = int(os.getenv("COVER_BAR_BLUR_POWER", "10"))
# Deprecated: kept for env compatibility; ignored (blur replaces opacity overlay).
COVER_BAR_OPACITY = float(os.getenv("COVER_BAR_OPACITY", "0.78"))

# TTS backends: auto | edge | piper | espeak | system_speech | pyttsx3
# Default: Microsoft Edge neural TTS (free, needs network) — NamMinh male VI.
TTS_BACKEND = os.getenv("TTS_BACKEND", "edge").strip().lower()
TTS_RATE = int(os.getenv("TTS_RATE", "175"))
TTS_VOICE_ID = os.getenv("TTS_VOICE_ID", "").strip()
# eSpeak voice id (Vietnamese = vi)
TTS_ESPEAK_VOICE = os.getenv("TTS_ESPEAK_VOICE", "vi").strip() or "vi"
# Edge TTS (Microsoft neural). Free; requires network.
TTS_EDGE_VOICE = os.getenv("TTS_EDGE_VOICE", "vi-VN-NamMinhNeural").strip() or (
    "vi-VN-NamMinhNeural"
)
# Optional Edge rate/pitch, e.g. "+0%", "-10Hz" (passed through to edge-tts).
TTS_EDGE_RATE = os.getenv("TTS_EDGE_RATE", "+0%").strip() or "+0%"
TTS_EDGE_PITCH = os.getenv("TTS_EDGE_PITCH", "+0Hz").strip() or "+0Hz"
# Piper ONNX model (Vietnamese). Prefer medium when present; override via env.
TTS_PIPER_MODEL = os.getenv(
    "TTS_PIPER_MODEL",
    str(MODELS_DIR / "piper" / "vi_VN-vais1000-medium.onnx"),
).strip()
# 0 = auto-detect from first synthesized WAV (recommended for Piper/Edge).
TTS_SAMPLE_RATE = int(os.getenv("TTS_SAMPLE_RATE", "0"))
# Mild speed-up only; prefer natural pace + spill into gaps (avoids chipmunk/garble).
TTS_MAX_TEMPO = float(os.getenv("TTS_MAX_TEMPO", "1.2"))

# Dub / mix — keep original very quiet so TTS stays intelligible (duck mode)
DUB_ORIGINAL_VOLUME = float(os.getenv("DUB_ORIGINAL_VOLUME", "0.04"))
DUB_TTS_VOLUME = float(os.getenv("DUB_TTS_VOLUME", "1.15"))
# When keeping music bed after vocal separation (duck under TTS a bit)
MUSIC_BED_VOLUME = float(os.getenv("MUSIC_BED_VOLUME", "0.45"))
# Demucs model for vocal/music split (first run downloads weights)
DEMUCS_MODEL = os.getenv("DEMUCS_MODEL", "htdemucs").strip() or "htdemucs"

# Render
OUTPUT_VIDEO_CODEC = os.getenv("OUTPUT_VIDEO_CODEC", "libx264")
OUTPUT_AUDIO_CODEC = os.getenv("OUTPUT_AUDIO_CODEC", "aac")
OUTPUT_CRF = int(os.getenv("OUTPUT_CRF", "20"))

# Logging
LOG_FILE = LOGS_DIR / "app.log"


def ensure_directories() -> None:
    """Create standard working directories if missing."""
    for path in (INPUT_DIR, OUTPUT_DIR, TEMP_DIR, LOGS_DIR, MODELS_DIR, JOBS_DIR):
        path.mkdir(parents=True, exist_ok=True)
