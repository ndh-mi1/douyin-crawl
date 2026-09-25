"""Smart acquisition strategy: browser first (a_bogus), yt-dlp fallback."""

from __future__ import annotations

import logging
from pathlib import Path

from core.douyin_source.strategies.base import MediaAcquisitionStrategy
from core.douyin_source.types import AcquireResult, DouyinVideoMeta
from core.errors import DouyinSourceError

logger = logging.getLogger(__name__)


def _is_fatal_douyin_error(message: str) -> bool:
    low = message.lower()
    return "note" in low or "vượt quá giới hạn" in low


class SmartAcquisitionStrategy(MediaAcquisitionStrategy):
    """
    Acquire Douyin videos intelligently.

    Order (2026-09): **browser first** when Chromium is installed, then yt-dlp.
    Douyin web detail needs client-side ``a_bogus``; yt-dlp currently 403s even
    with a cookies file. Browser + cookies (or residential IP) is the working path.
    No Chromium → yt-dlp only (needs cookies on cloud/datacenter).
    """

    name = "smart"

    def __init__(self, *, timeout_s: float = 120.0) -> None:
        self.timeout_s = float(timeout_s)

    def _strategy_order(self) -> list[str]:
        from core.douyin_source.strategies.browser import browser_available

        if browser_available():
            return ["browser", "ytdlp"]
        return ["ytdlp"]

    def acquire(
        self,
        meta: DouyinVideoMeta,
        *,
        work_dir: Path,
    ) -> AcquireResult:
        from core.douyin_source.strategies.browser import BrowserAcquisitionStrategy
        from core.douyin_source.strategies.ytdlp import YtDlpStrategy

        ytdlp = YtDlpStrategy(timeout_s=self.timeout_s)
        browser = BrowserAcquisitionStrategy(timeout_s=self.timeout_s)
        errors: list[str] = []

        for name in self._strategy_order():
            try:
                if name == "ytdlp":
                    logger.info("Smart acquire: trying yt-dlp")
                    return ytdlp.acquire(meta, work_dir=work_dir)
                logger.info("Smart acquire: trying browser")
                return browser.acquire(meta, work_dir=work_dir)
            except DouyinSourceError as exc:
                if _is_fatal_douyin_error(str(exc)):
                    raise
                logger.warning("Smart acquire %s failed: %s", name, exc)
                errors.append(f"{name}: {exc}")

        raise DouyinSourceError(
            "Không tải được video Douyin.\n" + "\n".join(errors)
            if errors
            else "Không tải được video Douyin."
        )

    async def async_acquire(
        self,
        meta: DouyinVideoMeta,
        *,
        work_dir: Path,
    ) -> AcquireResult:
        from core.douyin_source.strategies.browser import BrowserAcquisitionStrategy
        from core.douyin_source.strategies.ytdlp import YtDlpStrategy

        ytdlp = YtDlpStrategy(timeout_s=self.timeout_s)
        browser = BrowserAcquisitionStrategy(timeout_s=self.timeout_s)
        errors: list[str] = []

        for name in self._strategy_order():
            try:
                if name == "ytdlp":
                    logger.info("Smart acquire: trying yt-dlp")
                    return await ytdlp.async_acquire(meta, work_dir=work_dir)
                logger.info("Smart acquire: trying browser")
                return await browser.async_acquire(meta, work_dir=work_dir)
            except DouyinSourceError as exc:
                if _is_fatal_douyin_error(str(exc)):
                    raise
                logger.warning("Smart acquire %s failed: %s", name, exc)
                errors.append(f"{name}: {exc}")

        raise DouyinSourceError(
            "Không tải được video Douyin.\n" + "\n".join(errors)
            if errors
            else "Không tải được video Douyin."
        )
