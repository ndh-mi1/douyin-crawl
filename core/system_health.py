"""Lightweight probes for Web UI health bar (no network)."""

from __future__ import annotations

import shutil
from dataclasses import dataclass

import config


@dataclass(frozen=True)
class SystemHealthSnapshot:
    ffmpeg_ok: bool
    ffmpeg_path: str | None
    ffmpeg_error: str | None
    demucs_installed: bool
    lameenc_ok: bool
    keep_music_available: bool
    douyin_cookies_path: str | None
    douyin_cookies_ok: bool
    douyin_cookies_from_browser: str | None
    douyin_cookies_env: str
    douyin_cookies_error: str | None
    recommended_audio_mode: str
    gemini_configured: bool

    def as_dict(self) -> dict:
        return {
            "ffmpeg_ok": self.ffmpeg_ok,
            "ffmpeg_path": self.ffmpeg_path,
            "ffmpeg_error": self.ffmpeg_error,
            "demucs_installed": self.demucs_installed,
            "lameenc_ok": self.lameenc_ok,
            "keep_music_available": self.keep_music_available,
            "douyin_cookies_path": self.douyin_cookies_path,
            "douyin_cookies_ok": self.douyin_cookies_ok,
            "douyin_cookies_from_browser": self.douyin_cookies_from_browser,
            "douyin_cookies_env": self.douyin_cookies_env,
            "douyin_cookies_error": self.douyin_cookies_error,
            "recommended_audio_mode": self.recommended_audio_mode,
            "gemini_configured": self.gemini_configured,
        }


def probe_ffmpeg() -> tuple[bool, str | None, str | None]:
    path = shutil.which("ffmpeg")
    if not path:
        return False, None, "FFmpeg không có trên PATH."
    try:
        from core.ffmpeg_utils import require_ffmpeg

        resolved = require_ffmpeg()
        return True, resolved, None
    except Exception as exc:
        return False, path, str(exc)[:200]


def probe_demucs_installed() -> bool:
    try:
        import demucs  # noqa: F401

        return True
    except ImportError:
        return False


def probe_lameenc() -> bool:
    try:
        import lameenc  # noqa: F401

        return True
    except Exception:
        return False


def probe_douyin_cookies() -> tuple[str | None, bool, str, str | None]:
    """
    Returns (path, ok, env_source, error).

    Tries env bootstrap first so Render secrets show up without relying only
    on startup hooks (which older deploys may lack).
    """
    from core.douyin_source.strategies.ytdlp import cookies_env_present, ensure_cookies_file

    env_src = cookies_env_present()
    try:
        path = ensure_cookies_file()
        if path and path.is_file():
            return str(path), True, env_src, None
    except Exception as exc:
        return None, False, env_src, str(exc)[:300]
    browser = (config.DOUYIN_COOKIES_FROM_BROWSER or "").strip()
    if browser:
        return None, True, env_src, None
    return None, False, env_src, None


def collect_system_health() -> SystemHealthSnapshot:
    ffmpeg_ok, ffmpeg_path, ffmpeg_error = probe_ffmpeg()
    demucs_installed = probe_demucs_installed()
    lameenc_ok = probe_lameenc() if demucs_installed else False
    keep_music = demucs_installed and lameenc_ok
    cookies_path, cookies_ok, cookies_env, cookies_error = probe_douyin_cookies()
    browser = (config.DOUYIN_COOKIES_FROM_BROWSER or "").strip() or None
    recommended = "keep_music" if keep_music else "duck"
    from core.local_secrets import gemini_configured

    return SystemHealthSnapshot(
        ffmpeg_ok=ffmpeg_ok,
        ffmpeg_path=ffmpeg_path,
        ffmpeg_error=ffmpeg_error,
        demucs_installed=demucs_installed,
        lameenc_ok=lameenc_ok,
        keep_music_available=keep_music,
        douyin_cookies_path=cookies_path,
        douyin_cookies_ok=cookies_ok,
        douyin_cookies_from_browser=browser,
        douyin_cookies_env=cookies_env,
        douyin_cookies_error=cookies_error,
        recommended_audio_mode=recommended,
        gemini_configured=gemini_configured(),
    )
