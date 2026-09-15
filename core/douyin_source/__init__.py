"""Mandatory Douyin ingestion: discover → acquire → local paths for pipeline."""

from __future__ import annotations

from core.douyin_source.service import ingest_douyin_url, is_douyin_url
from core.douyin_source.resolver import extract_douyin_url, extract_douyin_urls
from core.douyin_source.types import AcquireResult, DouyinVideoMeta, ResolvedTarget

__all__ = [
    "AcquireResult",
    "DouyinVideoMeta",
    "ResolvedTarget",
    "extract_douyin_url",
    "extract_douyin_urls",
    "ingest_douyin_url",
    "is_douyin_url",
]
