"""
List a Douyin channel's videos with a real browser.

yt-dlp dropped its Douyin *user page* extractor, and plain HTTP requests to a
profile URL come back as the captcha interstitial: Douyin signs its listing API
(``a_bogus``) in page JavaScript, so only a real browser can ask for it. We
therefore drive Chromium with the user's own exported cookies, let the page
issue its own signed requests, and read the JSON it receives.

Nothing here solves a captcha. When Douyin shows one, we open a visible window
so the person at the keyboard can clear it themselves, then continue.
"""

from __future__ import annotations

import asyncio
import concurrent.futures
import http.cookiejar
import json
import logging
import os
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable

import config
from core.douyin_source.strategies.base import MediaAcquisitionStrategy
from core.douyin_source.strategies.ytdlp import resolve_cookies_file
from core.douyin_source.types import AcquireResult, DouyinVideoMeta
from core.downloader import validate_video_input
from core.errors import DouyinSourceError

logger = logging.getLogger(__name__)

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 Edg/128.0.0.0"
)
_LIST_API_HINT = "/aweme/post/"
_CAPTCHA_HINTS = ("验证码", "captcha", "verify")

_INSTALL_HINT = (
    "Cần trình duyệt Playwright để đọc danh sách kênh Douyin.\n"
    "  Chạy một lần:  pip install playwright  &&  python -m playwright install chromium"
)


def _sanitize_playwright_browsers_path() -> None:
    """
    Cursor's sandbox can set PLAYWRIGHT_BROWSERS_PATH to a partial cache where
    chromium_headless_shell is missing. Drop that override so we use the
    system-wide browsers the user installed with ``playwright install``.
    """
    root = (os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or "").strip()
    if not root:
        return
    base = Path(root)
    if not base.is_dir():
        os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)
        return
    has_shell = any(p.is_file() for p in base.glob("chromium_headless_shell-*/**/chrome-headless-shell*"))
    has_chrome = any(p.is_file() for p in base.glob("chromium-*/**/chrome*"))
    if not has_shell and not has_chrome:
        logger.warning(
            "Bỏ PLAYWRIGHT_BROWSERS_PATH=%s — không thấy Chromium đã cài.",
            root,
        )
        os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)


_sanitize_playwright_browsers_path()


def _load_cookies() -> list[dict[str, Any]]:
    """Convert the exported Netscape cookies.txt into Playwright cookie dicts."""
    path = resolve_cookies_file()
    if path is None:
        return []

    jar = http.cookiejar.MozillaCookieJar()
    try:
        jar.load(str(path), ignore_discard=True, ignore_expires=True)
    except (OSError, http.cookiejar.LoadError) as exc:
        raise DouyinSourceError(f"Không đọc được cookies Douyin: {exc}") from exc

    cookies: list[dict[str, Any]] = []
    for c in jar:
        cookie: dict[str, Any] = {
            "name": c.name,
            "value": c.value or "",
            "domain": c.domain,
            "path": c.path or "/",
            "secure": bool(c.secure),
        }
        if c.expires:
            cookie["expires"] = float(c.expires)
        cookies.append(cookie)
    return cookies


def _metas_from_payload(payload: dict[str, Any]) -> list[DouyinVideoMeta]:
    items = payload.get("aweme_list")
    if not isinstance(items, list):
        return []

    metas: list[DouyinVideoMeta] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        vid = str(item.get("aweme_id") or "").strip()
        if not vid:
            continue
        video = item.get("video") if isinstance(item.get("video"), dict) else {}
        duration_ms = video.get("duration") or item.get("duration")
        try:
            duration_s = float(duration_ms) / 1000.0 if duration_ms else None
        except (TypeError, ValueError):
            duration_s = None
        metas.append(
            DouyinVideoMeta(
                video_id=vid,
                webpage_url=f"https://www.douyin.com/video/{vid}",
                title=(str(item.get("desc") or "").strip() or None),
                duration_s=duration_s,
            )
        )
    return metas


def _dedupe(metas: list[DouyinVideoMeta]) -> list[DouyinVideoMeta]:
    seen: set[str] = set()
    out: list[DouyinVideoMeta] = []
    for meta in metas:
        if meta.video_id in seen:
            continue
        seen.add(meta.video_id)
        out.append(meta)
    return out


def browser_available() -> bool:
    try:
        import playwright.async_api  # noqa: F401
    except ImportError:
        return False
    custom_root = (os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or "").strip()
    candidate_dirs: list[Path] = []
    if custom_root:
        candidate_dirs.append(Path(custom_root))
    candidate_dirs.extend([
        Path("/ms-playwright"),
        Path.home() / ".cache" / "ms-playwright",
        Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright",
        Path.home() / "AppData" / "Local" / "ms-playwright",
    ])
    for d in candidate_dirs:
        if d.is_dir():
            if any(p.is_file() for p in d.glob("chromium*/**/chrome*")):
                return True
    return True


def _run_async(coro: Any) -> Any:
    """Run an async coroutine from either a synchronous context or an active asyncio loop."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop is not None and loop.is_running():
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coro).result()
    return asyncio.run(coro)


async def async_list_channel_videos(
    url: str,
    *,
    limit: int = 100,
    headless: bool | None = None,
    on_progress: Callable[[str], None] | None = None,
) -> list[DouyinVideoMeta]:
    """
    Return up to ``limit`` newest videos of a Douyin channel, newest first (async).

    Scrolls the profile page until enough videos are collected or the feed stops
    growing. Raises ``DouyinSourceError`` with an actionable message on captcha,
    missing browser, or an empty result.
    """
    try:
        from playwright.async_api import TimeoutError as PwTimeout
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise DouyinSourceError(_INSTALL_HINT) from exc

    limit = max(1, int(limit))
    if headless is None:
        headless = bool(config.DOUYIN_BROWSER_HEADLESS)
    cookies = _load_cookies()
    collected: list[DouyinVideoMeta] = []

    def note(msg: str) -> None:
        logger.info("douyin browser: %s", msg)
        if on_progress:
            on_progress(msg)

    async def run(run_headless: bool) -> list[DouyinVideoMeta]:
        found: list[DouyinVideoMeta] = []
        profile_dir = Path(config.DOUYIN_BROWSER_PROFILE_DIR)
        profile_dir.mkdir(parents=True, exist_ok=True)

        async with async_playwright() as pw:
            try:
                # A persistent profile keeps the Douyin session (and any captcha
                # the user cleared) so later runs are not challenged again.
                context = await pw.chromium.launch_persistent_context(
                    str(profile_dir),
                    headless=run_headless,
                    user_agent=_USER_AGENT,
                    locale="zh-CN",
                    viewport={"width": 1280, "height": 900},
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                        "--disable-setuid-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-gpu",
                    ],
                )
            except Exception as exc:  # noqa: BLE001 - playwright raises broad errors
                raise DouyinSourceError(f"{_INSTALL_HINT}\n  Chi tiết: {exc}") from exc

            browser = context  # persistent context owns the browser lifetime
            if cookies:
                try:
                    await context.add_cookies(cookies)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Bỏ qua cookies không hợp lệ: %s", exc)

            await context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            )
            page = context.pages[0] if context.pages else await context.new_page()

            async def on_response(response) -> None:
                if _LIST_API_HINT not in response.url:
                    return
                try:
                    payload = await response.json()
                except Exception:  # noqa: BLE001 - non-JSON or aborted body
                    return
                if isinstance(payload, dict):
                    found.extend(_metas_from_payload(payload))

            page.on("response", on_response)

            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
            except PwTimeout as exc:
                await browser.close()
                raise DouyinSourceError("Douyin không phản hồi (quá 45 giây).") from exc

            async def looks_like_captcha() -> bool:
                title = ((await page.title()) or "").lower()
                page_url = (page.url or "").lower()
                return any(h in title or h in page_url for h in _CAPTCHA_HINTS)

            if (await looks_like_captcha()) and not run_headless:
                note("Douyin hỏi xác minh — làm theo cửa sổ vừa mở, tôi sẽ đợi.")
                wait_until = time.monotonic() + float(config.DOUYIN_BROWSER_LOGIN_WAIT_S)
                while time.monotonic() < wait_until:
                    await page.wait_for_timeout(2000)
                    if found or not (await looks_like_captcha()):
                        note("Đã qua xác minh, tiếp tục đọc danh sách.")
                        break

            deadline = time.monotonic() + float(config.DOUYIN_BROWSER_TIMEOUT_S)
            stalled = 0
            while len(_dedupe(found)) < limit and time.monotonic() < deadline:
                await page.wait_for_timeout(1200)
                before = len(_dedupe(found))
                await page.mouse.wheel(0, 4000)
                await page.wait_for_timeout(1200)
                after = len(_dedupe(found))
                if after == before:
                    stalled += 1
                    if stalled >= 4:
                        break
                else:
                    stalled = 0
                    note(f"đã thấy {after} video…")

            hit_captcha = await looks_like_captcha()
            await browser.close()

            if hit_captcha and not found:
                raise _CaptchaBlocked()
            return _dedupe(found)

    try:
        collected = await run(headless)
    except _CaptchaBlocked:
        can_open_gui = (sys.platform == "win32") or bool(os.environ.get("DISPLAY"))
        if headless and can_open_gui:
            note("Douyin hỏi captcha — mở cửa sổ trình duyệt để bạn xác minh.")
            try:
                collected = await run(False)
            except _CaptchaBlocked as exc:
                raise DouyinSourceError(
                    "Douyin chặn bằng captcha. Mở douyin.com trên trình duyệt, "
                    "đăng nhập và xác minh, xuất lại cookies rồi thử lại."
                ) from exc
        else:
            raise DouyinSourceError(
                "Douyin chặn bằng captcha. Hãy thử lại sau ít phút hoặc cập nhật cookies Douyin."
            ) from None

    if not collected:
        raise DouyinSourceError(
            "Không đọc được video nào từ trang kênh. Kiểm tra link kênh và "
            "cookies Douyin (temp/douyin_cookies.txt) còn hiệu lực."
        )
    return collected[:limit]


def list_channel_videos(
    url: str,
    *,
    limit: int = 100,
    headless: bool | None = None,
    on_progress: Callable[[str], None] | None = None,
) -> list[DouyinVideoMeta]:
    """
    Return up to ``limit`` newest videos of a Douyin channel, newest first.
    Synchronous wrapper around ``async_list_channel_videos``.
    """
    return _run_async(
        async_list_channel_videos(
            url,
            limit=limit,
            headless=headless,
            on_progress=on_progress,
        )
    )


class _CaptchaBlocked(Exception):
    """Internal signal: retry with a visible window so the user can verify."""


def dump_debug(metas: list[DouyinVideoMeta], path: Path) -> None:
    """Write a listing to disk; used when diagnosing channel discovery."""
    path.write_text(
        json.dumps(
            [{"video_id": m.video_id, "title": m.title} for m in metas],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def _download_stream_file(
    stream_url: str,
    dest_path: Path,
    temp_path: Path,
    timeout_s: float,
    note: Callable[[str], None],
) -> None:
    note("Đang tải trực tiếp file MP4 chất lượng cao từ CDN...")
    headers = {
        "User-Agent": _USER_AGENT,
        "Referer": "https://www.douyin.com/",
    }
    req = urllib.request.Request(stream_url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            with open(temp_path, "wb") as f:
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
        if temp_path.stat().st_size == 0:
            raise DouyinSourceError("File video tải về từ Douyin bị rỗng (0 bytes).")
        temp_path.replace(dest_path)
    except Exception as exc:
        temp_path.unlink(missing_ok=True)
        if isinstance(exc, DouyinSourceError):
            raise
        raise DouyinSourceError(f"Lỗi khi tải stream video Douyin: {exc}") from exc


async def async_acquire_video_browser(
    meta: DouyinVideoMeta,
    *,
    work_dir: Path,
    timeout_s: float = 60.0,
    headless: bool | None = None,
    on_progress: Callable[[str], None] | None = None,
) -> AcquireResult:
    """Acquire one Douyin video by driving Chromium to bypass a_bogus / 403 anti-bot (async)."""
    try:
        from playwright.async_api import TimeoutError as PwTimeout
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise DouyinSourceError(_INSTALL_HINT) from exc

    work_dir = Path(work_dir).expanduser()
    work_dir.mkdir(parents=True, exist_ok=True)

    url = (meta.webpage_url or "").strip()
    if not url and meta.video_id and meta.video_id != "unknown":
        url = f"https://www.douyin.com/video/{meta.video_id}"
    if not url:
        raise DouyinSourceError("Không xác định được URL video Douyin để tải.")

    if headless is None:
        headless = bool(config.DOUYIN_BROWSER_HEADLESS)

    # For single video acquisition, public web player does not need cookies.
    # Only load cookies if explicitly configured via DOUYIN_COOKIES_FILE env var to avoid stale token blocks.
    cookies = _load_cookies() if config.DOUYIN_COOKIES_FILE else []

    def note(msg: str) -> None:
        logger.info("douyin browser acquire: %s", msg)
        if on_progress:
            on_progress(msg)

    def extract_play_url_and_meta(detail: dict[str, Any]) -> tuple[str | None, dict[str, Any]]:
        extracted_info: dict[str, Any] = {}
        if not isinstance(detail, dict):
            return None, extracted_info

        extracted_info["title"] = detail.get("desc")
        author = detail.get("author")
        if isinstance(author, dict):
            extracted_info["uploader_id"] = author.get("nickname") or author.get("unique_id")
        dur = detail.get("duration")
        if dur:
            try:
                extracted_info["duration_s"] = float(dur) / 1000.0
            except (TypeError, ValueError):
                pass

        video = detail.get("video")
        if not isinstance(video, dict):
            return None, extracted_info

        cover = video.get("cover")
        if isinstance(cover, dict) and cover.get("url_list"):
            extracted_info["thumbnail"] = cover["url_list"][0]

        # 1. Check bit_rate for highest quality unwatermarked stream (1080p > 720p > etc.)
        bitrates = video.get("bit_rate")
        if isinstance(bitrates, list) and bitrates:
            for item in bitrates:
                if not isinstance(item, dict):
                    continue
                gear = str(item.get("gear_name") or "")
                play_item = item.get("play_addr")
                if isinstance(play_item, dict):
                    u_list = play_item.get("url_list")
                    if isinstance(u_list, list) and u_list:
                        if "1080" in gear:
                            return u_list[0], extracted_info

            for item in bitrates:
                if isinstance(item, dict) and isinstance(item.get("play_addr"), dict):
                    u_list = item["play_addr"].get("url_list")
                    if isinstance(u_list, list) and u_list:
                        return u_list[0], extracted_info

        # 2. Fallback to play_addr.url_list
        play_addr = video.get("play_addr")
        if isinstance(play_addr, dict):
            u_list = play_addr.get("url_list")
            if isinstance(u_list, list) and u_list:
                return u_list[0], extracted_info

        return None, extracted_info

    async def run_session(run_headless: bool) -> tuple[str, dict[str, Any]]:
        profile_dir = Path(config.DOUYIN_BROWSER_PROFILE_DIR)
        profile_dir.mkdir(parents=True, exist_ok=True)

        found_stream_url: str | None = None
        found_meta: dict[str, Any] = {}

        async with async_playwright() as pw:
            try:
                context = await pw.chromium.launch_persistent_context(
                    str(profile_dir),
                    headless=run_headless,
                    user_agent=_USER_AGENT,
                    locale="zh-CN",
                    viewport={"width": 1280, "height": 900},
                    args=[
                        "--disable-blink-features=AutomationControlled",
                        "--no-sandbox",
                        "--disable-setuid-sandbox",
                        "--disable-dev-shm-usage",
                        "--disable-gpu",
                    ],
                )
            except Exception as exc:
                raise DouyinSourceError(f"{_INSTALL_HINT}\n  Chi tiết: {exc}") from exc

            if cookies:
                try:
                    await context.add_cookies(cookies)
                except Exception as exc:
                    logger.warning("Bỏ qua cookies không hợp lệ: %s", exc)

            await context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            )
            page = context.pages[0] if context.pages else await context.new_page()

            async def on_response(response) -> None:
                nonlocal found_stream_url, found_meta
                r_url = response.url
                if "aweme/detail" in r_url or "web/aweme/detail" in r_url:
                    try:
                        payload = await response.json()
                    except Exception:
                        return
                    if isinstance(payload, dict):
                        detail = payload.get("aweme_detail")
                        if isinstance(detail, dict):
                            s_url, s_meta = extract_play_url_and_meta(detail)
                            if s_url and not found_stream_url:
                                found_stream_url = s_url
                                found_meta.update(s_meta)

            page.on("response", on_response)

            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            except PwTimeout as exc:
                await context.close()
                raise DouyinSourceError("Douyin không phản hồi (quá 30 giây).") from exc

            async def looks_like_captcha() -> bool:
                title = ((await page.title()) or "").lower()
                page_url = (page.url or "").lower()
                return any(h in title or h in page_url for h in ("验证码", "captcha"))

            if (await looks_like_captcha()) and not run_headless:
                note("Douyin hỏi xác minh — làm theo cửa sổ vừa mở, tôi sẽ đợi.")
                wait_until = time.monotonic() + float(config.DOUYIN_BROWSER_LOGIN_WAIT_S)
                while time.monotonic() < wait_until:
                    await page.wait_for_timeout(2000)
                    if found_stream_url or not (await looks_like_captcha()):
                        note("Đã qua xác minh, tiếp tục tải video.")
                        break

            deadline = time.monotonic() + min(timeout_s, 25.0)
            while time.monotonic() < deadline:
                if found_stream_url:
                    break
                try:
                    v_info = await page.evaluate('''() => {
                        const videos = Array.from(document.querySelectorAll('video'));
                        return videos.map(v => ({
                            src: v.src || (v.querySelector('source') ? v.querySelector('source').src : ''),
                            duration: v.duration
                        }));
                    }''')
                    if isinstance(v_info, list):
                        for v in v_info:
                            if isinstance(v, dict) and v.get("duration") and v["duration"] > 3:
                                src = v.get("src")
                                if src and src.startswith("http"):
                                    found_stream_url = src
                                    if "duration_s" not in found_meta:
                                        found_meta["duration_s"] = float(v["duration"])
                                    break
                except Exception:
                    pass
                if found_stream_url:
                    break
                await page.wait_for_timeout(500)

            hit_captcha = await looks_like_captcha()
            await context.close()

            if hit_captcha and not found_stream_url:
                raise _CaptchaBlocked()

            if not found_stream_url:
                raise DouyinSourceError(
                    f"Không tìm thấy luồng video từ link Douyin {url}. "
                    "Vui lòng kiểm tra lại link video hợp lệ."
                )

            return found_stream_url, found_meta

    try:
        stream_url, extra_meta = await run_session(headless)
    except _CaptchaBlocked:
        can_open_gui = (sys.platform == "win32") or bool(os.environ.get("DISPLAY"))
        if headless and can_open_gui:
            note("Douyin hỏi captcha — mở cửa sổ trình duyệt để bạn xác minh.")
            try:
                stream_url, extra_meta = await run_session(False)
            except _CaptchaBlocked as exc:
                raise DouyinSourceError(
                    "Douyin chặn bằng captcha. Mở douyin.com trên trình duyệt, "
                    "đăng nhập và xác minh, xuất lại cookies rồi thử lại."
                ) from exc
        else:
            raise DouyinSourceError(
                "Douyin chặn bằng captcha. Hãy thử lại sau ít phút."
            ) from None

    dur_s = extra_meta.get("duration_s") or meta.duration_s
    max_dur = config.MAX_VIDEO_DURATION_S
    if max_dur > 0 and dur_s is not None and dur_s > max_dur:
        raise DouyinSourceError(
            f"Video Douyin dài {dur_s:.1f}s, vượt quá giới hạn cho phép {max_dur:.0f}s "
            f"(tối đa {int(max_dur // 60)} phút). Vui lòng chọn clip ngắn hơn."
        )

    vid_stem = meta.video_id if (meta.video_id and meta.video_id != "unknown") else "douyin_video"
    dest_path = work_dir / f"{vid_stem}.mp4"
    temp_path = work_dir / f"{vid_stem}.part"

    await asyncio.to_thread(
        _download_stream_file, stream_url, dest_path, temp_path, timeout_s, note
    )

    validated_path = validate_video_input(dest_path, check_ffmpeg=True)

    updated_meta = DouyinVideoMeta(
        video_id=meta.video_id if (meta.video_id and meta.video_id != "unknown") else vid_stem,
        webpage_url=meta.webpage_url or url,
        title=extra_meta.get("title") or meta.title,
        duration_s=extra_meta.get("duration_s") or meta.duration_s,
        uploader_id=extra_meta.get("uploader_id") or meta.uploader_id,
        thumbnail=extra_meta.get("thumbnail") or meta.thumbnail,
    )
    return AcquireResult(local_path=validated_path, meta=updated_meta)


def acquire_video_browser(
    meta: DouyinVideoMeta,
    *,
    work_dir: Path,
    timeout_s: float = 60.0,
    headless: bool | None = None,
    on_progress: Callable[[str], None] | None = None,
) -> AcquireResult:
    """Acquire one Douyin video by driving Chromium to bypass a_bogus / 403 anti-bot (sync wrapper)."""
    return _run_async(
        async_acquire_video_browser(
            meta,
            work_dir=work_dir,
            timeout_s=timeout_s,
            headless=headless,
            on_progress=on_progress,
        )
    )


class BrowserAcquisitionStrategy(MediaAcquisitionStrategy):
    """Acquire one Douyin video by driving Chromium."""

    name = "browser"

    def __init__(self, *, timeout_s: float = 60.0, headless: bool | None = None) -> None:
        self.timeout_s = float(timeout_s)
        self.headless = headless

    def acquire(
        self,
        meta: DouyinVideoMeta,
        *,
        work_dir: Path,
    ) -> AcquireResult:
        return acquire_video_browser(
            meta,
            work_dir=work_dir,
            timeout_s=self.timeout_s,
            headless=self.headless,
        )

    async def async_acquire(
        self,
        meta: DouyinVideoMeta,
        *,
        work_dir: Path,
    ) -> AcquireResult:
        return await async_acquire_video_browser(
            meta,
            work_dir=work_dir,
            timeout_s=self.timeout_s,
            headless=self.headless,
        )

