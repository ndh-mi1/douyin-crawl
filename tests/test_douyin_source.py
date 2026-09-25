"""Tests for Douyin URL resolver + ingest facade (mocked acquisition)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from core.douyin_source.discovery import discover_videos
from core.douyin_source.resolver import (
    extract_douyin_url,
    is_douyin_note_url,
    is_douyin_url,
    resolve_douyin_url,
)
from core.douyin_source.service import ingest_douyin_url
from core.douyin_source.state import load_state, mark_ingested, was_ingested
from core.douyin_source.strategies.base import MediaAcquisitionStrategy
from core.douyin_source.types import AcquireResult, DouyinVideoMeta, ResolvedTarget
from core.errors import DouyinSourceError


def test_is_douyin_url() -> None:
    assert is_douyin_url("https://www.douyin.com/video/7123456789")
    assert is_douyin_url("https://v.douyin.com/AbCdEf/")
    assert not is_douyin_url("https://cdn.example.com/a.mp4")
    assert not is_douyin_url("input/x.mp4")


def test_extract_from_share_paste() -> None:
    paste = (
        "3.05 09/08 dNw:/ :4pm C@H.VL 妆教来喽 # 新手化妆教程 "
        "# 一些适合淡人的彩妆 # 交出我的人生腮红 # 媚女风  "
        "https://v.douyin.com/oUxfnWQ87eo/ "
        "复制此链接，打开Dou音搜索，直接观看视频"
    )
    found = extract_douyin_url(paste)
    assert found == "https://v.douyin.com/oUxfnWQ87eo"
    assert is_douyin_url(paste)
    target = resolve_douyin_url(paste)
    assert target.kind == "video"
    assert target.raw_url == "https://v.douyin.com/oUxfnWQ87eo"


def test_extract_rejects_text_without_url() -> None:
    assert extract_douyin_url("妆教来喽 #新手化妆教程 复制此链接") is None
    with pytest.raises(DouyinSourceError):
        resolve_douyin_url("chỉ chữ không có link")


def test_note_url_rejected() -> None:
    note = "https://www.douyin.com/note/7124988519021399299"
    assert is_douyin_note_url(note)
    with pytest.raises(DouyinSourceError, match="NOTE"):
        resolve_douyin_url(note)


def test_resolve_video_url() -> None:
    target = resolve_douyin_url("https://www.douyin.com/video/7123456789012345678")
    assert target.kind == "video"
    assert target.video_id == "7123456789012345678"


def test_resolve_user_url() -> None:
    target = resolve_douyin_url(
        "https://www.douyin.com/user/MS4wLjABAAAA_example_sec_uid_value"
    )
    assert target.kind == "account"
    assert target.account is not None
    assert target.account.sec_uid is not None


def test_resolve_user_url_drops_app_query() -> None:
    """A profile link copied from the app carries ?vid=… that opens one video."""
    target = resolve_douyin_url(
        "https://www.douyin.com/user/MS4wLjABAAAA_example_sec_uid_value"
        "?from_tab_name=main&vid=7677561731266269609"
    )
    assert target.kind == "account"
    assert target.raw_url == (
        "https://www.douyin.com/user/MS4wLjABAAAA_example_sec_uid_value"
    )


def test_browser_listing_reads_the_pages_own_json() -> None:
    from core.douyin_source.strategies.browser import _metas_from_payload

    metas = _metas_from_payload(
        {
            "aweme_list": [
                {
                    "aweme_id": "7677561731266269609",
                    "desc": "clip một",
                    "video": {"duration": 30719},
                },
                {"aweme_id": "", "desc": "bỏ qua vì thiếu id"},
                {"aweme_id": "7676444868591319977", "desc": "clip hai"},
            ]
        }
    )
    assert [m.video_id for m in metas] == [
        "7677561731266269609",
        "7676444868591319977",
    ]
    assert metas[0].duration_s == pytest.approx(30.719)
    assert metas[0].webpage_url == "https://www.douyin.com/video/7677561731266269609"
    assert metas[1].duration_s is None


def test_account_listing_uses_browser_then_falls_back(monkeypatch) -> None:
    """yt-dlp has no user-page extractor, so the browser strategy leads."""
    import config as cfg
    from core.douyin_source import discovery

    monkeypatch.setattr(cfg, "DOUYIN_LIST_STRATEGY", "browser")
    calls: list[str] = []

    def fake_browser(url, *, limit):
        calls.append("browser")
        return [DouyinVideoMeta(video_id="1", webpage_url=url)]

    monkeypatch.setattr(
        "core.douyin_source.strategies.browser.list_channel_videos", fake_browser
    )
    assert discovery.list_account_videos("https://x/user/a", limit=5)[0].video_id == "1"
    assert calls == ["browser"]

    def broken_browser(url, *, limit):
        raise DouyinSourceError("captcha")

    monkeypatch.setattr(
        "core.douyin_source.strategies.browser.list_channel_videos", broken_browser
    )
    monkeypatch.setattr(
        discovery,
        "extract_flat_entries",
        lambda url, *, limit: [DouyinVideoMeta(video_id="2", webpage_url=url)],
    )
    assert discovery.list_account_videos("https://x/user/a", limit=5)[0].video_id == "2"


def test_browser_error_wins_when_both_strategies_fail(monkeypatch) -> None:
    """The browser message is the actionable one; yt-dlp only says «Unsupported URL»."""
    import config as cfg
    from core.douyin_source import discovery

    monkeypatch.setattr(cfg, "DOUYIN_LIST_STRATEGY", "browser")
    monkeypatch.setattr(
        "core.douyin_source.strategies.browser.list_channel_videos",
        lambda url, *, limit: (_ for _ in ()).throw(DouyinSourceError("captcha")),
    )
    monkeypatch.setattr(
        discovery,
        "extract_flat_entries",
        lambda url, *, limit: (_ for _ in ()).throw(DouyinSourceError("Unsupported URL")),
    )
    with pytest.raises(DouyinSourceError, match="captcha"):
        discovery.list_account_videos("https://x/user/a", limit=5)


def test_resolve_rejects_non_douyin() -> None:
    with pytest.raises(DouyinSourceError):
        resolve_douyin_url("https://www.youtube.com/watch?v=abc")


def test_state_dedupe(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    assert not was_ingested("vid1", path=path)
    mark_ingested("vid1", path=path)
    assert was_ingested("vid1", path=path)
    loaded = load_state(path)
    assert "vid1" in loaded["ingested_ids"]


class FakeStrategy(MediaAcquisitionStrategy):
    name = "fake"

    def acquire(self, meta: DouyinVideoMeta, *, work_dir: Path) -> AcquireResult:
        work_dir.mkdir(parents=True, exist_ok=True)
        dest = work_dir / f"{meta.video_id}.mp4"
        dest.write_bytes(b"\x00\x00\x00\x18ftypmp42")
        return AcquireResult(meta=meta, local_path=dest)


def test_ingest_single_video_mocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "core.douyin_source.strategies.ytdlp.validate_video_input",
        lambda p, check_ffmpeg=True: Path(p).resolve(),
    )
    # FakeStrategy writes file; ingest calls validate via strategy — our Fake
    # skips validate. Patch service mark only.
    out = tmp_path / "out"
    state = tmp_path / "state.json"
    url = "https://www.douyin.com/video/7111111111111111111"
    results = ingest_douyin_url(
        url,
        limit=1,
        out_dir=out,
        strategy=FakeStrategy(),
        state_path=state,
    )
    assert len(results) == 1
    assert results[0].local_path.is_file()
    assert was_ingested("7111111111111111111", path=state)


def test_discover_short_link_skips_listing() -> None:
    target = ResolvedTarget(
        kind="video",
        raw_url="https://v.douyin.com/oUxfnWQ87eo",
        video_id=None,
    )
    metas = discover_videos(target, limit=1)
    assert len(metas) == 1
    assert metas[0].webpage_url == "https://v.douyin.com/oUxfnWQ87eo"


def test_cookies_args_file_xor_browser(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from core.douyin_source.strategies import ytdlp as ytdlp_mod

    cookies = tmp_path / "douyin_cookies.txt"
    cookies.write_text("# Netscape\n", encoding="utf-8")
    monkeypatch.setattr(ytdlp_mod.config, "TEMP_DIR", tmp_path)
    monkeypatch.setattr(ytdlp_mod.config, "DOUYIN_COOKIES_FILE", "")
    monkeypatch.setattr(ytdlp_mod.config, "DOUYIN_COOKIES_FROM_BROWSER", "edge")
    monkeypatch.delenv("DOUYIN_COOKIES_FILE", raising=False)
    monkeypatch.delenv("DOUYIN_COOKIES_FROM_BROWSER", raising=False)
    args = ytdlp_mod._cookies_args()
    assert args[:2] == ["--cookies", str(cookies.resolve())]
    assert "--cookies-from-browser" not in args


def test_cookies_failure_message_mentions_env() -> None:
    from core.douyin_source.strategies import ytdlp as ytdlp_mod

    msg = ytdlp_mod._format_yt_dlp_failure(
        "list Douyin entries",
        "ERROR: Could not copy Chrome cookie database. See https://github.com/yt-dlp/yt-dlp/issues/7271",
    )
    assert "export_douyin_cookies" in msg or "douyin_cookies.txt" in msg


def test_extract_flat_entries_mocked() -> None:
    from core.douyin_source.strategies import ytdlp as ytdlp_mod

    class FakeProc:
        returncode = 0
        stdout = '{"entries":[{"id":"a1","title":"t1","webpage_url":"https://www.douyin.com/video/a1"}]}'
        stderr = ""

    with patch.object(ytdlp_mod, "_run_yt_dlp", return_value=FakeProc()):
        metas = ytdlp_mod.extract_flat_entries(
            "https://www.douyin.com/user/MS4w",
            limit=4,
        )
    assert len(metas) == 1
    assert metas[0].video_id == "a1"


def test_get_default_strategy_returns_smart() -> None:
    from core.douyin_source.strategies.base import get_default_strategy
    from core.douyin_source.strategies.smart import SmartAcquisitionStrategy

    strat = get_default_strategy()
    assert isinstance(strat, SmartAcquisitionStrategy)
    assert strat.name == "smart"


def test_smart_strategy_calls_browser(tmp_path: Path) -> None:
    from core.douyin_source.strategies.browser import BrowserAcquisitionStrategy
    from core.douyin_source.strategies.smart import SmartAcquisitionStrategy

    dummy_meta = DouyinVideoMeta(video_id="123", webpage_url="https://www.douyin.com/video/123")
    dummy_res = AcquireResult(local_path=tmp_path / "123.mp4", meta=dummy_meta)

    with patch("core.douyin_source.strategies.browser.browser_available", return_value=True):
        with patch.object(
            BrowserAcquisitionStrategy, "acquire", return_value=dummy_res
        ) as mock_acquire:
            strat = SmartAcquisitionStrategy()
            res = strat.acquire(dummy_meta, work_dir=tmp_path)
            assert res.local_path == tmp_path / "123.mp4"
            mock_acquire.assert_called_once()


def test_smart_strategy_skips_browser_when_chromium_missing(tmp_path: Path) -> None:
    from core.douyin_source.strategies.browser import BrowserAcquisitionStrategy
    from core.douyin_source.strategies.smart import SmartAcquisitionStrategy
    from core.douyin_source.strategies.ytdlp import YtDlpStrategy

    dummy_meta = DouyinVideoMeta(video_id="789", webpage_url="https://www.douyin.com/video/789")
    dummy_res = AcquireResult(local_path=tmp_path / "789.mp4", meta=dummy_meta)

    with patch("core.douyin_source.strategies.browser.browser_available", return_value=False):
        with patch.object(BrowserAcquisitionStrategy, "acquire") as mock_browser:
            with patch.object(YtDlpStrategy, "acquire", return_value=dummy_res) as mock_ytdlp:
                strat = SmartAcquisitionStrategy()
                res = strat.acquire(dummy_meta, work_dir=tmp_path)
                assert res.local_path == tmp_path / "789.mp4"
                mock_browser.assert_not_called()
                mock_ytdlp.assert_called_once()


def test_bootstrap_cookies_from_env_content(tmp_path: Path, monkeypatch) -> None:
    from core.douyin_source.strategies import ytdlp as ytdlp_mod

    monkeypatch.setattr(ytdlp_mod.config, "TEMP_DIR", tmp_path)
    body = "# Netscape HTTP Cookie File\n.douyin.com\tTRUE\t/\tFALSE\t0\tsessionid\tabc\n"
    monkeypatch.setenv("DOUYIN_COOKIES_CONTENT", body)
    monkeypatch.delenv("DOUYIN_COOKIES_B64", raising=False)
    monkeypatch.delenv("DOUYIN_COOKIES_GZ_B64", raising=False)
    path = ytdlp_mod.bootstrap_cookies_from_env()
    assert path is not None
    assert path.is_file()
    assert "sessionid" in path.read_text(encoding="utf-8")


def test_bootstrap_cookies_from_gz_b64(tmp_path: Path, monkeypatch) -> None:
    import base64
    import gzip

    from core.douyin_source.strategies import ytdlp as ytdlp_mod

    monkeypatch.setattr(ytdlp_mod.config, "TEMP_DIR", tmp_path)
    body = "# Netscape HTTP Cookie File\n.douyin.com\tTRUE\t/\tFALSE\t0\tsessionid\txyz\n"
    gz_b64 = base64.b64encode(gzip.compress(body.encode("utf-8"))).decode("ascii")
    monkeypatch.delenv("DOUYIN_COOKIES_CONTENT", raising=False)
    monkeypatch.delenv("DOUYIN_COOKIES_B64", raising=False)
    for i in range(1, 5):
        monkeypatch.delenv(f"DOUYIN_COOKIES_B64_{i}", raising=False)
    monkeypatch.setenv("DOUYIN_COOKIES_GZ_B64", gz_b64)
    path = ytdlp_mod.bootstrap_cookies_from_env()
    assert path is not None
    assert "sessionid" in path.read_text(encoding="utf-8")


def test_bootstrap_cookies_gz_pasted_into_b64_key(tmp_path: Path, monkeypatch) -> None:
    """User pasted DOUYIN_COOKIES_GZ_B64 content into DOUYIN_COOKIES_B64 by mistake."""
    import base64
    import gzip

    from core.douyin_source.strategies import ytdlp as ytdlp_mod

    monkeypatch.setattr(ytdlp_mod.config, "TEMP_DIR", tmp_path)
    body = "# Netscape HTTP Cookie File\n.douyin.com\tTRUE\t/\tFALSE\t0\tsessionid\tmix\n"
    gz_b64 = base64.b64encode(gzip.compress(body.encode("utf-8"))).decode("ascii")
    monkeypatch.delenv("DOUYIN_COOKIES_CONTENT", raising=False)
    monkeypatch.delenv("DOUYIN_COOKIES_GZ_B64", raising=False)
    for i in range(1, 5):
        monkeypatch.delenv(f"DOUYIN_COOKIES_B64_{i}", raising=False)
    monkeypatch.setenv("DOUYIN_COOKIES_B64", gz_b64)
    path = ytdlp_mod.bootstrap_cookies_from_env()
    assert path is not None
    assert "sessionid" in path.read_text(encoding="utf-8")
    import base64

    from core.douyin_source.strategies import ytdlp as ytdlp_mod

    monkeypatch.setattr(ytdlp_mod.config, "TEMP_DIR", tmp_path)
    body = "# Netscape HTTP Cookie File\n.douyin.com\tTRUE\t/\tFALSE\t0\tsessionid\tpart\n"
    b64 = base64.b64encode(body.encode("utf-8")).decode("ascii")
    mid = max(1, len(b64) // 2)
    monkeypatch.delenv("DOUYIN_COOKIES_CONTENT", raising=False)
    monkeypatch.delenv("DOUYIN_COOKIES_B64", raising=False)
    monkeypatch.delenv("DOUYIN_COOKIES_GZ_B64", raising=False)
    monkeypatch.setenv("DOUYIN_COOKIES_B64_1", b64[:mid])
    monkeypatch.setenv("DOUYIN_COOKIES_B64_2", b64[mid:])
    path = ytdlp_mod.bootstrap_cookies_from_env()
    assert path is not None
    assert "sessionid" in path.read_text(encoding="utf-8")


def test_browser_available_false_without_chromium_binary(tmp_path: Path, monkeypatch) -> None:
    from core.douyin_source.strategies import browser as browser_mod

    empty = tmp_path / "empty-ms-playwright"
    empty.mkdir()
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(empty))
    monkeypatch.setattr(browser_mod.Path, "home", lambda: tmp_path / "no-home")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "no-local"))
    assert browser_mod.browser_available() is False


def test_smart_strategy_falls_back_to_ytdlp(tmp_path: Path) -> None:
    from core.douyin_source.strategies.browser import BrowserAcquisitionStrategy
    from core.douyin_source.strategies.smart import SmartAcquisitionStrategy
    from core.douyin_source.strategies.ytdlp import YtDlpStrategy

    dummy_meta = DouyinVideoMeta(video_id="456", webpage_url="https://www.douyin.com/video/456")
    dummy_res = AcquireResult(local_path=tmp_path / "456.mp4", meta=dummy_meta)

    with patch("core.douyin_source.strategies.browser.browser_available", return_value=True):
        with patch.object(
            BrowserAcquisitionStrategy,
            "acquire",
            side_effect=DouyinSourceError("browser timeout"),
        ):
            with patch.object(YtDlpStrategy, "acquire", return_value=dummy_res) as mock_ytdlp:
                strat = SmartAcquisitionStrategy()
                res = strat.acquire(dummy_meta, work_dir=tmp_path)
                assert res.local_path == tmp_path / "456.mp4"
                mock_ytdlp.assert_called_once()


def test_ytdlp_acquire_falls_back_to_browser(tmp_path: Path) -> None:
    from core.douyin_source.strategies.browser import BrowserAcquisitionStrategy
    from core.douyin_source.strategies.ytdlp import YtDlpStrategy

    class FailProc:
        returncode = 1
        stdout = ""
        stderr = "ERROR: Fresh cookies (not necessarily logged in) are needed"

    dummy_meta = DouyinVideoMeta(video_id="789", webpage_url="https://www.douyin.com/video/789")
    dummy_res = AcquireResult(local_path=tmp_path / "789.mp4", meta=dummy_meta)

    with patch("core.douyin_source.strategies.ytdlp._run_yt_dlp", return_value=FailProc()):
        with patch("core.douyin_source.strategies.browser.browser_available", return_value=True):
            with patch.object(BrowserAcquisitionStrategy, "acquire", return_value=dummy_res) as mock_b:
                strat = YtDlpStrategy()
                res = strat.acquire(dummy_meta, work_dir=tmp_path)
                assert res.local_path == tmp_path / "789.mp4"
                mock_b.assert_called_once()


def test_async_acquire_smart_and_browser(tmp_path: Path) -> None:
    import asyncio
    from unittest.mock import AsyncMock
    from core.douyin_source.strategies.browser import (
        BrowserAcquisitionStrategy,
        acquire_video_browser,
        list_channel_videos,
    )
    from core.douyin_source.strategies.smart import SmartAcquisitionStrategy

    dummy_meta = DouyinVideoMeta(video_id="999", webpage_url="https://www.douyin.com/video/999")
    dummy_res = AcquireResult(local_path=tmp_path / "999.mp4", meta=dummy_meta)

    async def _run() -> None:
        # Test SmartAcquisitionStrategy.async_acquire
        with patch("core.douyin_source.strategies.browser.browser_available", return_value=True):
            with patch.object(BrowserAcquisitionStrategy, "async_acquire", new=AsyncMock(return_value=dummy_res)):
                strat = SmartAcquisitionStrategy()
                res = await strat.async_acquire(dummy_meta, work_dir=tmp_path)
                assert res.local_path == tmp_path / "999.mp4"

        # Test calling sync wrapper acquire_video_browser directly while inside an active asyncio loop
        with patch("core.douyin_source.strategies.browser.async_acquire_video_browser", new=AsyncMock(return_value=dummy_res)):
            res_sync = acquire_video_browser(dummy_meta, work_dir=tmp_path)
            assert res_sync.local_path == tmp_path / "999.mp4"

        # Test calling sync wrapper list_channel_videos directly while inside an active asyncio loop
        with patch("core.douyin_source.strategies.browser.async_list_channel_videos", new=AsyncMock(return_value=[dummy_meta])):
            res_list = list_channel_videos("https://www.douyin.com/user/test")
            assert len(res_list) == 1

    asyncio.run(_run())

