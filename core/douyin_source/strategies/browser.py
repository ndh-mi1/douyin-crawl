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

import http.cookiejar
import json
import logging
import os
import time
from pathlib import Path
from typing import Any, Callable

import config
from core.douyin_source.strategies.ytdlp import resolve_cookies_file
from core.douyin_source.types import DouyinVideoMeta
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
    has_shell = any(base.glob("chromium_headless_shell-*/chrome-headless-shell-win64/chrome-headless-shell.exe"))
    has_chrome = any(base.glob("chromium-*/chrome-win64/chrome.exe"))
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
        import playwright.sync_api  # noqa: F401
    except ImportError:
        return False
    return True


def list_channel_videos(
    url: str,
    *,
    limit: int = 100,
    headless: bool | None = None,
    on_progress: Callable[[str], None] | None = None,
) -> list[DouyinVideoMeta]:
    """
    Return up to ``limit`` newest videos of a Douyin channel, newest first.

    Scrolls the profile page until enough videos are collected or the feed stops
    growing. Raises ``DouyinSourceError`` with an actionable message on captcha,
    missing browser, or an empty result.
    """
    try:
        from playwright.sync_api import TimeoutError as PwTimeout
        from playwright.sync_api import sync_playwright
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

    def run(run_headless: bool) -> list[DouyinVideoMeta]:
        found: list[DouyinVideoMeta] = []
        profile_dir = Path(config.DOUYIN_BROWSER_PROFILE_DIR)
        profile_dir.mkdir(parents=True, exist_ok=True)

        with sync_playwright() as pw:
            try:
                # A persistent profile keeps the Douyin session (and any captcha
                # the user cleared) so later runs are not challenged again.
                context = pw.chromium.launch_persistent_context(
                    str(profile_dir),
                    headless=run_headless,
                    user_agent=_USER_AGENT,
                    locale="zh-CN",
                    viewport={"width": 1280, "height": 900},
                    args=["--disable-blink-features=AutomationControlled"],
                )
            except Exception as exc:  # noqa: BLE001 - playwright raises broad errors
                raise DouyinSourceError(f"{_INSTALL_HINT}\n  Chi tiết: {exc}") from exc

            browser = context  # persistent context owns the browser lifetime
            if cookies:
                try:
                    context.add_cookies(cookies)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Bỏ qua cookies không hợp lệ: %s", exc)

            context.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            )
            page = context.pages[0] if context.pages else context.new_page()

            def on_response(response) -> None:
                if _LIST_API_HINT not in response.url:
                    return
                try:
                    payload = response.json()
                except Exception:  # noqa: BLE001 - non-JSON or aborted body
                    return
                if isinstance(payload, dict):
                    found.extend(_metas_from_payload(payload))

            page.on("response", on_response)

            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45_000)
            except PwTimeout as exc:
                browser.close()
                raise DouyinSourceError("Douyin không phản hồi (quá 45 giây).") from exc

            def looks_like_captcha() -> bool:
                title = (page.title() or "").lower()
                page_url = (page.url or "").lower()
                return any(h in title or h in page_url for h in _CAPTCHA_HINTS)

            if looks_like_captcha() and not run_headless:
                note("Douyin hỏi xác minh — làm theo cửa sổ vừa mở, tôi sẽ đợi.")
                wait_until = time.monotonic() + float(config.DOUYIN_BROWSER_LOGIN_WAIT_S)
                while time.monotonic() < wait_until:
                    page.wait_for_timeout(2000)
                    if found or not looks_like_captcha():
                        note("Đã qua xác minh, tiếp tục đọc danh sách.")
                        break

            deadline = time.monotonic() + float(config.DOUYIN_BROWSER_TIMEOUT_S)
            stalled = 0
            while len(_dedupe(found)) < limit and time.monotonic() < deadline:
                page.wait_for_timeout(1200)
                before = len(_dedupe(found))
                page.mouse.wheel(0, 4000)
                page.wait_for_timeout(1200)
                after = len(_dedupe(found))
                if after == before:
                    stalled += 1
                    if stalled >= 4:
                        break
                else:
                    stalled = 0
                    note(f"đã thấy {after} video…")

            hit_captcha = looks_like_captcha()
            browser.close()

            if hit_captcha and not found:
                raise _CaptchaBlocked()
            return _dedupe(found)

    try:
        collected = run(headless)
    except _CaptchaBlocked:
        if headless:
            note("Douyin hỏi captcha — mở cửa sổ trình duyệt để bạn xác minh.")
            try:
                collected = run(False)
            except _CaptchaBlocked as exc:
                raise DouyinSourceError(
                    "Douyin chặn bằng captcha. Mở douyin.com trên trình duyệt, "
                    "đăng nhập và xác minh, xuất lại cookies rồi thử lại."
                ) from exc
        else:
            raise DouyinSourceError(
                "Douyin chặn bằng captcha. Xác minh trên trình duyệt rồi thử lại."
            ) from None

    if not collected:
        raise DouyinSourceError(
            "Không đọc được video nào từ trang kênh. Kiểm tra link kênh và "
            "cookies Douyin (temp/douyin_cookies.txt) còn hiệu lực."
        )
    return collected[:limit]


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
