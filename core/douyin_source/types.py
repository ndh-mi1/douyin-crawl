"""Typed models for Douyin ingestion."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal


@dataclass(frozen=True)
class DouyinAccount:
    """Resolved Douyin account / channel identity."""

    raw_url: str
    user_id: str | None = None
    sec_uid: str | None = None
    unique_id: str | None = None


@dataclass(frozen=True)
class DouyinVideoMeta:
    """Minimal metadata for one Douyin video."""

    video_id: str
    webpage_url: str
    title: str | None = None
    duration_s: float | None = None
    uploader_id: str | None = None
    thumbnail: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AcquireResult:
    meta: DouyinVideoMeta
    local_path: Path


@dataclass(frozen=True)
class ResolvedTarget:
    kind: Literal["video", "account"]
    raw_url: str
    video_id: str | None = None
    account: DouyinAccount | None = None
