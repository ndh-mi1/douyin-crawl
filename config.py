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
LOCAL_SECRETS_FILE = TEMP_DIR / "local_secrets.env"


def load_local_secrets() -> None:
    """Load ``temp/local_secrets.env`` into os.environ (gitignored)."""
    path = LOCAL_SECRETS_FILE
    if not path.is_file():
        return
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            raw = line.strip()
            if not raw or raw.startswith("#") or "=" not in raw:
                continue
            key, _, value = raw.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and value and not os.environ.get(key):
                os.environ[key] = value
    except OSError:
        return


load_local_secrets()
GLOSSARY_USER_FILE = Path(
    os.getenv("TRANSLATE_GLOSSARY_USER_FILE", str(TEMP_DIR / "glossary_user.json"))
).expanduser()

SUPPORTED_VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".mkv", ".webm"})

# Hugging Face lookups must fail fast; a filtered network used to stall ASR for
# many minutes before any model was loaded.
os.environ.setdefault("HF_HUB_ETAG_TIMEOUT", "10")
os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "60")

# Whisper / speech-to-text (medium+ recommended for readable Chinese subs)
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "medium")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "auto")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "float16")
WHISPER_CUDA_PROBE = os.getenv("WHISPER_CUDA_PROBE", "1").strip().lower() not in {
    "0",
    "false",
    "no",
}
WHISPER_BEAM_SIZE = int(os.getenv("WHISPER_BEAM_SIZE", "3"))
WHISPER_BEAM_SIZE_FAST = int(os.getenv("WHISPER_BEAM_SIZE_FAST", "1"))
WHISPER_BEAM_SIZE_QUALITY = int(os.getenv("WHISPER_BEAM_SIZE_QUALITY", "5"))
WHISPER_VAD_FILTER = os.getenv("WHISPER_VAD_FILTER", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}
# Clamp ASR segments that span silence/BGM (fixes sub/TTS drift on long Douyin ads).
WHISPER_MAX_SEGMENT_SEC = float(os.getenv("WHISPER_MAX_SEGMENT_SEC", "18"))
WHISPER_MIN_CHARS_PER_SEC = float(os.getenv("WHISPER_MIN_CHARS_PER_SEC", "3.5"))
# Helps Mandarin dialogue ASR; override via env if needed.
WHISPER_INITIAL_PROMPT = os.getenv(
    "WHISPER_INITIAL_PROMPT",
    "以下是中文短剧视频的普通话对白字幕。",
).strip()
# Translate backend: auto | mymemory | google | argos
# auto: try Google → MyMemory → Argos (Google often better; SSL fail → MyMemory).
TRANSLATE_BACKEND = os.getenv("TRANSLATE_BACKEND", "auto").strip().lower()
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
    "低头": "cúi đầu",
    "看着一般": "trông cũng bình thường",
    "不好意思": "xin lỗi",
    "没事": "không sao",
    "加油": "cố lên",
    "谢谢": "cảm ơn",
    "对不起": "xin lỗi",
    "老板": "sếp",
    "宝贝": "cưng",
}

# Translation
SOURCE_LANGUAGE = os.getenv("SOURCE_LANGUAGE", "zh")
TARGET_LANGUAGE = os.getenv("TARGET_LANGUAGE", "vi")

# Subtitles — Segoe UI renders Vietnamese well on Windows; Arial fallback in players
SUBTITLE_FONT = os.getenv("SUBTITLE_FONT", "Segoe UI")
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
COVER_BAR_BLUR_POWER = int(os.getenv("COVER_BAR_BLUR_POWER", "6"))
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
# Demucs input quality. The 16 kHz ASR track would cap the music bed at 8 kHz.
MUSIC_SEPARATION_SAMPLE_RATE = int(os.getenv("MUSIC_SEPARATION_SAMPLE_RATE", "44100"))
MUSIC_SEPARATION_CHANNELS = int(os.getenv("MUSIC_SEPARATION_CHANNELS", "2"))
# A dub line may start at most this early relative to its ZH cue.
TTS_MAX_PULL_EARLY_S = float(os.getenv("TTS_MAX_PULL_EARLY_S", "0.6"))
# Used only when Edge refuses a sentence with the main voice, to avoid silent clips.
TTS_EDGE_VOICE_FALLBACK = os.getenv(
    "TTS_EDGE_VOICE_FALLBACK", "vi-VN-HoaiMyNeural"
).strip() or "vi-VN-HoaiMyNeural"
# Cap one Edge synthesis attempt. Its websocket can stall with no data and no
# error, which froze a job for 16 minutes on a single sentence.
TTS_EDGE_ATTEMPT_TIMEOUT_S = float(os.getenv("TTS_EDGE_ATTEMPT_TIMEOUT_S", "25"))
# Optional Edge rate/pitch, e.g. "+0%", "-10Hz" (passed through to edge-tts).
TTS_EDGE_RATE = os.getenv("TTS_EDGE_RATE", "+0%").strip() or "+0%"
# Preset «Xịn» used to read 5% slower, which pushed the dub behind the original
# speech on back-to-back cues. Natural pace keeps it aligned.
TTS_EDGE_RATE_QUALITY = os.getenv("TTS_EDGE_RATE_QUALITY", "+0%").strip() or "+0%"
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
# When TTS backlog drifts past ZH cues, allow a higher tempo cap so the dub can
# catch up within a run of back-to-back cues instead of drifting seconds late.
TTS_MAX_TEMPO_BACKLOG = float(os.getenv("TTS_MAX_TEMPO_BACKLOG", "1.5"))
# Characters a Vietnamese Edge voice speaks per second at natural pace. Used to
# budget translation length so lines fit their cue.
TTS_VI_CHARS_PER_SEC = float(os.getenv("TTS_VI_CHARS_PER_SEC", "15"))

# Dub / mix — clearer VI speech over bed (sidechain duck + light compression)
# Default dub mode rides over the original audio, so the bed must stay audible;
# the sidechain duck pulls it down whenever the Vietnamese voice speaks.
DUB_ORIGINAL_VOLUME = float(os.getenv("DUB_ORIGINAL_VOLUME", "0.22"))
DUB_TTS_VOLUME = float(os.getenv("DUB_TTS_VOLUME", "1.12"))
# Instrumental bed under TTS (after Demucs); sidechain duck lowers bed when speech plays
MUSIC_BED_VOLUME = float(os.getenv("MUSIC_BED_VOLUME", "0.38"))
# Polish: high-pass bed, compress speech, sidechain duck music under dialogue
MIX_QUALITY_ENHANCE = os.getenv("MIX_QUALITY_ENHANCE", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}
MIX_SIDECHAIN_DUCK = os.getenv("MIX_SIDECHAIN_DUCK", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}
MIX_BED_HIGHPASS_HZ = int(os.getenv("MIX_BED_HIGHPASS_HZ", "90"))
MIX_SPEECH_HIGHPASS_HZ = int(os.getenv("MIX_SPEECH_HIGHPASS_HZ", "80"))
# After amix: loudnorm targeting speech-forward streaming level
MIX_LOUDNORM = os.getenv("MIX_LOUDNORM", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}
MIX_LOUDNORM_I = float(os.getenv("MIX_LOUDNORM_I", "-16"))
MIX_LOUDNORM_TP = float(os.getenv("MIX_LOUDNORM_TP", "-1.5"))
MIX_LOUDNORM_LRA = float(os.getenv("MIX_LOUDNORM_LRA", "11"))
# Demucs model for vocal/music split (first run downloads weights)
DEMUCS_MODEL = os.getenv("DEMUCS_MODEL", "htdemucs").strip() or "htdemucs"

# Render
OUTPUT_VIDEO_CODEC = os.getenv("OUTPUT_VIDEO_CODEC", "libx264")
OUTPUT_AUDIO_CODEC = os.getenv("OUTPUT_AUDIO_CODEC", "aac")
OUTPUT_AUDIO_BITRATE = os.getenv("OUTPUT_AUDIO_BITRATE", "192k").strip()
OUTPUT_AUDIO_SAMPLE_RATE = int(os.getenv("OUTPUT_AUDIO_SAMPLE_RATE", "48000"))
OUTPUT_CRF = int(os.getenv("OUTPUT_CRF", "20"))

# Douyin ingest defaults
DOUYIN_DEFAULT_LIMIT = int(os.getenv("DOUYIN_DEFAULT_LIMIT", "4"))
# Netscape cookies.txt (optional). If unset, auto-use temp/douyin_cookies.txt when present.
DOUYIN_COOKIES_FILE = os.getenv("DOUYIN_COOKIES_FILE", "").strip()
# yt-dlp --cookies-from-browser value, e.g. chrome / edge / firefox (user's own browser).
DOUYIN_COOKIES_FROM_BROWSER = os.getenv("DOUYIN_COOKIES_FROM_BROWSER", "").strip()

# Channel listing. yt-dlp has no Douyin *user page* extractor and plain HTTP
# gets the captcha interstitial, so a real browser drives the profile page and
# reads the listing JSON the page itself requests. See docs/DECISIONS.md.
DOUYIN_LIST_STRATEGY = os.getenv("DOUYIN_LIST_STRATEGY", "browser").strip().lower()
# Whisper hallucinates subtitle credits over music-only clips. Drop a cue when
# the model itself doubts there was speech (both thresholds must be crossed).
WHISPER_MAX_NO_SPEECH_PROB = float(os.getenv("WHISPER_MAX_NO_SPEECH_PROB", "0.6"))
WHISPER_MIN_AVG_LOGPROB = float(os.getenv("WHISPER_MIN_AVG_LOGPROB", "-1.0"))
DOUYIN_BROWSER_HEADLESS = os.getenv("DOUYIN_BROWSER_HEADLESS", "1") not in {"0", "false", "False"}
DOUYIN_BROWSER_TIMEOUT_S = float(os.getenv("DOUYIN_BROWSER_TIMEOUT_S", "90"))
# Persistent Chromium profile: keeps the Douyin session the user signed in with,
# so a captcha cleared once is not asked again on every run.
DOUYIN_BROWSER_PROFILE_DIR = os.getenv(
    "DOUYIN_BROWSER_PROFILE_DIR", str(TEMP_DIR / "douyin_browser")
)
# How long to wait for the person to clear a captcha in the visible window.
DOUYIN_BROWSER_LOGIN_WAIT_S = float(os.getenv("DOUYIN_BROWSER_LOGIN_WAIT_S", "240"))

# Channel feed (daily auto scrape)
FEED_CONFIG_FILE = Path(
    os.getenv("FEED_CONFIG_FILE", str(TEMP_DIR / "feed_config.json"))
).expanduser()
FEED_STATE_FILE = Path(
    os.getenv("FEED_STATE_FILE", str(TEMP_DIR / "feed_state.json"))
).expanduser()
# Per channel, per day. 5 channels x 3 clips is roughly 2.5 h of CPU here.
FEED_DAILY_LIMIT = int(os.getenv("FEED_DAILY_LIMIT", "3"))
FEED_CATALOG_LIMIT = int(os.getenv("FEED_CATALOG_LIMIT", "100"))
# How many times a clip is retried on later runs before the queue moves past it.
FEED_MAX_ATTEMPTS = int(os.getenv("FEED_MAX_ATTEMPTS", "2"))
FEED_MAX_CHANNELS = int(os.getenv("FEED_MAX_CHANNELS", "5"))
FEED_SCHEDULER_ENABLED = os.getenv("FEED_SCHEDULER_ENABLED", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}
FEED_CHECK_INTERVAL_S = int(os.getenv("FEED_CHECK_INTERVAL_S", "3600"))

# Gemini polish (user-provided API key; network)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash").strip() or "gemini-3.6-flash"
GEMINI_POLISH_ENABLED = os.getenv("GEMINI_POLISH_ENABLED", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}
GEMINI_CHUNK_LINES = int(os.getenv("GEMINI_CHUNK_LINES", "24"))
GEMINI_TEMPERATURE = float(os.getenv("GEMINI_TEMPERATURE", "0.25"))
GEMINI_MAX_OUTPUT_TOKENS = int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "8192"))
GEMINI_TIMEOUT_S = float(os.getenv("GEMINI_TIMEOUT_S", "120"))
# Job UI: seconds without status.json update before showing «treo» (per stage)
JOB_STALE_SECS_DEFAULT = int(os.getenv("JOB_STALE_SECS", "120"))
# ASR and Demucs now beat every ~20s while working, so silence really is a hang.
JOB_STALE_SECS_TRANSCRIBE = int(os.getenv("JOB_STALE_SECS_TRANSCRIBE", "120"))
JOB_STALE_SECS_SEPARATE = int(os.getenv("JOB_STALE_SECS_SEPARATE", "180"))
JOB_STALE_SECS_TTS = int(os.getenv("JOB_STALE_SECS_TTS", "300"))
JOB_STALE_SECS_RENDER = int(os.getenv("JOB_STALE_SECS_RENDER", "1800"))
PIPELINE_REUSE_ARTIFACTS = os.getenv("PIPELINE_REUSE_ARTIFACTS", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}


def ensure_directories() -> None:
    """Create standard working directories if missing."""
    for path in (INPUT_DIR, OUTPUT_DIR, TEMP_DIR, LOGS_DIR, MODELS_DIR, JOBS_DIR):
        path.mkdir(parents=True, exist_ok=True)
