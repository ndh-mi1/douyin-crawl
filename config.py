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
    """Load standard ``.env`` and ``temp/local_secrets.env`` into os.environ (gitignored)."""
    for candidate in (PROJECT_ROOT / ".env", LOCAL_SECRETS_FILE):
        if not candidate.is_file():
            continue
        try:
            for line in candidate.read_text(encoding="utf-8").splitlines():
                raw = line.strip()
                if not raw or raw.startswith("#") or "=" not in raw:
                    continue
                key, _, value = raw.partition("=")
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and value and not os.environ.get(key):
                    os.environ[key] = value
        except OSError:
            continue


load_local_secrets()
GLOSSARY_USER_FILE = Path(
    os.getenv("TRANSLATE_GLOSSARY_USER_FILE", str(TEMP_DIR / "glossary_user.json"))
).expanduser()

SUPPORTED_VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".mkv", ".webm"})
MAX_VIDEO_DURATION_S = float(os.getenv("MAX_VIDEO_DURATION_S", "180.0"))

# Hugging Face lookups must fail fast; a filtered network used to stall ASR for
# many minutes before any model was loaded.
os.environ.setdefault("HF_HUB_ETAG_TIMEOUT", "10")
os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "60")

# Whisper / speech-to-text
# On Render Free (~512MB) medium Whisper OOMs mid-transcribe. Auto-light defaults
# when RENDER* is set; Windows desktop keeps medium for quality.
_ON_RENDER = bool(
    (os.getenv("RENDER") or "").strip()
    or (os.getenv("RENDER_SERVICE_ID") or "").strip()
    or (os.getenv("DOUYIN_CLOUD_LIGHT") or "").strip().lower() in {"1", "true", "yes"}
)
_WHISPER_MODEL_DEFAULT = "tiny" if _ON_RENDER else "medium"
_WHISPER_COMPUTE_DEFAULT = "int8" if _ON_RENDER else "float16"
_WHISPER_BEAM_DEFAULT = "1" if _ON_RENDER else "3"

WHISPER_MODEL = os.getenv("WHISPER_MODEL", _WHISPER_MODEL_DEFAULT)
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "auto")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", _WHISPER_COMPUTE_DEFAULT)
WHISPER_CUDA_PROBE = os.getenv("WHISPER_CUDA_PROBE", "1").strip().lower() not in {
    "0",
    "false",
    "no",
}
WHISPER_BEAM_SIZE = int(os.getenv("WHISPER_BEAM_SIZE", _WHISPER_BEAM_DEFAULT))
WHISPER_BEAM_SIZE_FAST = int(os.getenv("WHISPER_BEAM_SIZE_FAST", "1"))
WHISPER_BEAM_SIZE_QUALITY = int(
    os.getenv("WHISPER_BEAM_SIZE_QUALITY", "5" if not _ON_RENDER else "1")
)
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
# Channel tag burned at the top of every rendered clip (e.g. "@kienthucnhanloai").
# Size is relative to the subtitle size; alpha 0 = opaque, 255 = invisible.
WATERMARK_SIZE_RATIO = float(os.getenv("WATERMARK_SIZE_RATIO", "0.62"))
WATERMARK_ALPHA = int(os.getenv("WATERMARK_ALPHA", "60"))
WATERMARK_MARGIN_V = int(os.getenv("WATERMARK_MARGIN_V", "48"))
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
# Douyin burns Chinese subtitles at roughly 68-76% of the height on vertical
# clips, so the frosted band has to reach that high to hide them. Landscape
# clips keep them near the edge, where a tall band would cover the picture.
COVER_BAR_HEIGHT_RATIO = float(os.getenv("COVER_BAR_HEIGHT_RATIO", "0.33"))
COVER_BAR_HEIGHT_RATIO_WIDE = float(os.getenv("COVER_BAR_HEIGHT_RATIO_WIDE", "0.16"))
# Extra lightly-blurred strip above the band, to avoid a hard visible seam.
COVER_BAR_FEATHER_RATIO = float(os.getenv("COVER_BAR_FEATHER_RATIO", "0.05"))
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
# Sentences synthesized at once. Edge TTS is free, so a storm of connections
# invites rate limiting; 4 removed most of the wall clock without new errors.
TTS_EDGE_CONCURRENCY = max(1, int(os.getenv("TTS_EDGE_CONCURRENCY", "4")))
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
# auto = probe h264_nvenc / h264_qsv / h264_amf with a real encode, then fall
# back to libx264. Set an explicit encoder name to skip the probe.
OUTPUT_VIDEO_ENCODER = os.getenv("OUTPUT_VIDEO_ENCODER", "auto").strip() or "auto"

# Publish prep (after render): cover image + Reels-sized parts.
# Everything lands under output/reels/<video stem>/ so the finished MP4s in
# output/ are never touched.
PUBLISH_DIR = Path(os.getenv("PUBLISH_DIR", str(OUTPUT_DIR / "reels"))).expanduser()
# One JPEG per clip, no re-encode of the video: cheap enough to always produce.
THUMBNAIL_ENABLED = os.getenv("THUMBNAIL_ENABLED", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}
# Candidate frames scored for brightness + detail; second 0 is usually a fade-in.
THUMBNAIL_CANDIDATES = max(2, int(os.getenv("THUMBNAIL_CANDIDATES", "6")))
# Skip this share of the clip at each end when hunting for a cover frame.
THUMBNAIL_EDGE_SKIP = float(os.getenv("THUMBNAIL_EDGE_SKIP", "0.08"))
THUMBNAIL_HEIGHT = int(os.getenv("THUMBNAIL_HEIGHT", "1920"))
THUMBNAIL_JPEG_QUALITY = int(os.getenv("THUMBNAIL_JPEG_QUALITY", "92"))
# Title fonts must carry the full Vietnamese diacritics; first usable one wins.
THUMBNAIL_FONT_CANDIDATES = tuple(
    part.strip()
    for part in os.getenv(
        "THUMBNAIL_FONT_CANDIDATES",
        "segoeuib.ttf,seguisb.ttf,arialbd.ttf,tahomabd.ttf,verdanab.ttf,segoeui.ttf,arial.ttf",
    ).split(",")
    if part.strip()
)

# Facebook Reels accepts 3-90 s only, so anything longer cannot be posted at
# all. Splitting therefore runs by default, but it never touches a clip that is
# already short enough, so a normal short clip is not re-encoded.
SPLIT_ENABLED = os.getenv("SPLIT_ENABLED", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}
# Aim below the hard 90 s ceiling so a cut nudged to a silence still fits.
SPLIT_TARGET_SECS = float(os.getenv("SPLIT_TARGET_SECS", "85"))
SPLIT_MAX_SECS = float(os.getenv("SPLIT_MAX_SECS", "90"))
SPLIT_MIN_SECS = float(os.getenv("SPLIT_MIN_SECS", "3"))
# A cut may move this far from the ideal mark to land in a silence between cues.
SPLIT_SEARCH_WINDOW_SECS = float(os.getenv("SPLIT_SEARCH_WINDOW_SECS", "20"))
# crop | pad. Pad keeps every pixel (and our burned-in subtitles); crop would
# throw away the sides of a landscape clip.
SPLIT_ASPECT_MODE = os.getenv("SPLIT_ASPECT_MODE", "pad").strip().lower()
SPLIT_TARGET_WIDTH = int(os.getenv("SPLIT_TARGET_WIDTH", "1080"))
SPLIT_TARGET_HEIGHT = int(os.getenv("SPLIT_TARGET_HEIGHT", "1920"))

# Douyin ingest defaults
DOUYIN_DEFAULT_LIMIT = int(os.getenv("DOUYIN_DEFAULT_LIMIT", "4"))
# Netscape cookies.txt (optional). If unset, auto-use temp/douyin_cookies.txt when present.
DOUYIN_COOKIES_FILE = os.getenv("DOUYIN_COOKIES_FILE", "").strip()
# Cloud (Render): paste Netscape body / base64 / gzip-base64 into env; webui bootstraps
# temp/douyin_cookies.txt. Prefer DOUYIN_COOKIES_GZ_B64 (shorter) or B64_1..N chunks.
# Never commit these values. Helper: scripts/make_render_cookie_env.ps1
DOUYIN_COOKIES_CONTENT = os.getenv("DOUYIN_COOKIES_CONTENT", "").strip()
DOUYIN_COOKIES_B64 = os.getenv("DOUYIN_COOKIES_B64", "").strip()
DOUYIN_COOKIES_GZ_B64 = os.getenv("DOUYIN_COOKIES_GZ_B64", "").strip()
# yt-dlp --cookies-from-browser value, e.g. chrome / edge / firefox (user's own browser).
DOUYIN_COOKIES_FROM_BROWSER = os.getenv("DOUYIN_COOKIES_FROM_BROWSER", "").strip()
# Video acquisition strategy: auto (smart: browser first, fallback yt-dlp) | browser | ytdlp
DOUYIN_ACQUIRE_STRATEGY = os.getenv("DOUYIN_ACQUIRE_STRATEGY", "auto").strip().lower()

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
# How many Douyin user links one logical channel may pull from.
FEED_MAX_SOURCE_URLS = int(os.getenv("FEED_MAX_SOURCE_URLS", "10"))
# Clips produced at the same time inside one feed run. ASR already spreads over
# every core, so two clips each run slower; measured on 2026-08-30, two together
# still finished in 380 s against 496 s one after the other, i.e. 1.3x the
# throughput. Going higher risks RAM (one Whisper medium per clip).
FEED_CONCURRENCY = max(1, int(os.getenv("FEED_CONCURRENCY", "2")))
FEED_SCHEDULER_ENABLED = os.getenv("FEED_SCHEDULER_ENABLED", "0").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
FEED_CHECK_INTERVAL_S = int(os.getenv("FEED_CHECK_INTERVAL_S", "3600"))

# Gemini polish (user-provided API key; network)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.6-flash").strip() or "gemini-3.6-flash"
# gemini-3.6-flash only allows ~20 requests/day on the free tier, which one
# channel run can exhaust. Flash-Lite has a far larger daily allowance and is
# still much better than shipping raw machine translation.
GEMINI_MODEL_FALLBACK = os.getenv("GEMINI_MODEL_FALLBACK", "gemini-3.1-flash-lite").strip()
GEMINI_POLISH_ENABLED = os.getenv("GEMINI_POLISH_ENABLED", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}
GEMINI_CHUNK_LINES = int(os.getenv("GEMINI_CHUNK_LINES", "24"))
GEMINI_TEMPERATURE = float(os.getenv("GEMINI_TEMPERATURE", "0.25"))
GEMINI_MAX_OUTPUT_TOKENS = int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "8192"))
# Gemini 3 counts hidden reasoning against maxOutputTokens; "low" keeps the
# budget for the answer. Set empty to let the model decide.
GEMINI_THINKING_LEVEL = os.getenv("GEMINI_THINKING_LEVEL", "low").strip()
GEMINI_TIMEOUT_S = float(os.getenv("GEMINI_TIMEOUT_S", "120"))
# Free-tier Gemini limits requests per minute; a 429 only clears by waiting.
GEMINI_RETRIES = int(os.getenv("GEMINI_RETRIES", "4"))
GEMINI_RETRY_WAIT_S = float(os.getenv("GEMINI_RETRY_WAIT_S", "20"))
GEMINI_RETRY_WAIT_MAX_S = float(os.getenv("GEMINI_RETRY_WAIT_MAX_S", "65"))

# Polish backup cascade (Groq / OpenRouter)
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free").strip()

# Account billing: 1 credit = 1 minute of source video (ceil, min 1).
FREE_MINUTES = int(os.getenv("FREE_MINUTES", "10"))
# Cloud Render showroom: disable Douyin ingest / job pipeline (App-only runtime).
WEB_PIPELINE_ENABLED = os.getenv("WEB_PIPELINE_ENABLED", "1").strip().lower() not in {
    "0",
    "false",
    "no",
    "off",
}

# PayOS payment gateway secrets
PAYOS_CLIENT_ID = os.getenv("PAYOS_CLIENT_ID", "").strip()
PAYOS_API_KEY = os.getenv("PAYOS_API_KEY", "").strip()
PAYOS_CHECKSUM_KEY = os.getenv("PAYOS_CHECKSUM_KEY", "").strip()

# Supabase database secrets (Phase 19 Cloud Dual-driver)
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()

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
    for path in (
        INPUT_DIR,
        OUTPUT_DIR,
        TEMP_DIR,
        LOGS_DIR,
        MODELS_DIR,
        JOBS_DIR,
        PUBLISH_DIR,
    ):
        path.mkdir(parents=True, exist_ok=True)
