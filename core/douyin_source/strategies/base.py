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


def get_default_strategy() -> MediaAcquisitionStrategy:
    from core.douyin_source.strategies.ytdlp import YtDlpStrategy

    return YtDlpStrategy()
