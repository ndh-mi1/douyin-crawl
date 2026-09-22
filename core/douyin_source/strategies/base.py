"""Media acquisition strategy protocol."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from core.douyin_source.types import AcquireResult, DouyinVideoMeta


class MediaAcquisitionStrategy(ABC):
    """Download one Douyin video to a local file."""

    name: str = "base"

    @abstractmethod
    def acquire(
        self,
        meta: DouyinVideoMeta,
        *,
        work_dir: Path,
    ) -> AcquireResult:
        """Fetch media for ``meta`` into ``work_dir`` and return local path."""

    async def async_acquire(
        self,
        meta: DouyinVideoMeta,
        *,
        work_dir: Path,
    ) -> AcquireResult:
        """Fetch media asynchronously for ``meta`` into ``work_dir`` and return local path."""
        import asyncio
        return await asyncio.to_thread(self.acquire, meta, work_dir=work_dir)


def get_default_strategy() -> MediaAcquisitionStrategy:
    import config

    mode = getattr(config, "DOUYIN_ACQUIRE_STRATEGY", "auto").strip().lower()
    if mode == "browser":
        from core.douyin_source.strategies.browser import BrowserAcquisitionStrategy

        return BrowserAcquisitionStrategy()
    if mode == "ytdlp":
        from core.douyin_source.strategies.ytdlp import YtDlpStrategy

        return YtDlpStrategy()

    from core.douyin_source.strategies.smart import SmartAcquisitionStrategy

    return SmartAcquisitionStrategy()

