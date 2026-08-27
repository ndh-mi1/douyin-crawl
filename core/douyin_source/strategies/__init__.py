"""Acquisition strategies package."""

from core.douyin_source.strategies.base import (
    MediaAcquisitionStrategy,
    get_default_strategy,
)

__all__ = ["MediaAcquisitionStrategy", "get_default_strategy"]
