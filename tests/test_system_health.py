"""Tests for system health probes."""

from __future__ import annotations

from unittest.mock import patch

from core.system_health import collect_system_health, probe_douyin_cookies, probe_ffmpeg


def test_probe_ffmpeg_when_missing(monkeypatch) -> None:
    monkeypatch.setattr("shutil.which", lambda name: None if name == "ffmpeg" else "/bin/ffprobe")
    ok, path, err = probe_ffmpeg()
    assert ok is False
    assert path is None
    assert err


def test_collect_system_health_mocked() -> None:
    with (
        patch("core.system_health.probe_ffmpeg", return_value=(True, "ffmpeg", None)),
        patch("core.system_health.probe_demucs_installed", return_value=False),
        patch("core.system_health.probe_lameenc", return_value=False),
        patch(
            "core.system_health.probe_douyin_cookies",
            return_value=(None, False, "none", None),
        ),
    ):
        snap = collect_system_health()
    assert snap.ffmpeg_ok is True
    assert snap.keep_music_available is False
    assert snap.recommended_audio_mode == "duck"
    assert snap.douyin_cookies_ok is False
    assert snap.douyin_cookies_env == "none"


def test_probe_douyin_cookies_ok_when_file(monkeypatch, tmp_path) -> None:
    cookie = tmp_path / "douyin_cookies.txt"
    cookie.write_text("# Netscape\n", encoding="utf-8")
    with patch(
        "core.douyin_source.strategies.ytdlp.ensure_cookies_file",
        return_value=cookie,
    ), patch(
        "core.douyin_source.strategies.ytdlp.cookies_env_present",
        return_value="none",
    ):
        path, ok, env, err = probe_douyin_cookies()
    assert ok is True
    assert path == str(cookie)
    assert env == "none"
    assert err is None
