"""Smart acquisition strategy: prefers Browser (bypasses a_bogus / 403), falls back to yt-dlp."""

from __future__ import annotations

import logging
from pathlib import Path

from core.douyin_source.strategies.base import MediaAcquisitionStrategy
from core.douyin_source.types import AcquireResult, DouyinVideoMeta
from core.errors import DouyinSourceError

logger = logging.getLogger(__name__)


class SmartAcquisitionStrategy(MediaAcquisitionStrategy):
    """
    Acquire Douyin videos intelligently:
    1. If Playwright Chromium is available, use BrowserAcquisitionStrategy.
       This natively executes Douyin's page JS to generate a_bogus signatures
       and downloads high quality unwatermarked CDN streams without 403 errors.
    2. If Browser is not available or fails, gracefully fall back to YtDlpStrategy.
    """

    name = "smart"

    def __init__(self, *, timeout_s: float = 120.0) -> None:
        self.timeout_s = float(timeout_s)

    def acquire(
        self,
        meta: DouyinVideoMeta,
        *,
        work_dir: Path,
    ) -> AcquireResult:
        from core.douyin_source.strategies.browser import (
            BrowserAcquisitionStrategy,
            browser_available,
        )
        from core.douyin_source.strategies.ytdlp import YtDlpStrategy

        if browser_available():
            try:
                return BrowserAcquisitionStrategy(timeout_s=self.timeout_s).acquire(
                    meta, work_dir=work_dir
                )
            except DouyinSourceError as exc:
                low = str(exc).lower()
                if "note" in low or "vượt quá giới hạn" in low:
                    raise
                logger.warning(
                    "Browser acquisition failed (%s); trying yt-dlp fallback...",
                    exc,
                )
                try:
                    return YtDlpStrategy(timeout_s=self.timeout_s).acquire(
                        meta, work_dir=work_dir
                    )
                except DouyinSourceError:
                    raise exc from None

        return YtDlpStrategy(timeout_s=self.timeout_s).acquire(
            meta, work_dir=work_dir
        )

    async def async_acquire(
        self,
        meta: DouyinVideoMeta,
        *,
        work_dir: Path,
    ) -> AcquireResult:
        from core.douyin_source.strategies.browser import (
            BrowserAcquisitionStrategy,
            browser_available,
        )
        from core.douyin_source.strategies.ytdlp import YtDlpStrategy

        if browser_available():
            try:
                return await BrowserAcquisitionStrategy(timeout_s=self.timeout_s).async_acquire(
                    meta, work_dir=work_dir
                )
            except DouyinSourceError as exc:
                low = str(exc).lower()
                if "note" in low or "vượt quá giới hạn" in low:
                    raise
                logger.warning(
                    "Browser acquisition failed (%s); trying yt-dlp fallback...",
                    exc,
                )
                try:
                    return await YtDlpStrategy(timeout_s=self.timeout_s).async_acquire(
                        meta, work_dir=work_dir
                    )
                except DouyinSourceError:
                    raise exc from None

        return await YtDlpStrategy(timeout_s=self.timeout_s).async_acquire(
            meta, work_dir=work_dir
        )
