"""Facade: Douyin URL → list of local video paths."""

from __future__ import annotations

import logging
from pathlib import Path

import config
from core.douyin_source.discovery import discover_videos
from core.douyin_source.resolver import (
    expand_douyin_url,
    is_douyin_url,
    reject_if_note,
    resolve_douyin_url,
)
from core.douyin_source.state import mark_ingested, was_ingested
from core.douyin_source.strategies.base import (
    MediaAcquisitionStrategy,
    get_default_strategy,
)
from core.douyin_source.types import AcquireResult
from core.errors import DouyinSourceError

logger = logging.getLogger(__name__)

# Re-export for callers
__all__ = ["ingest_douyin_url", "is_douyin_url"]


def ingest_douyin_url(
    url: str,
    *,
    limit: int = 4,
    out_dir: str | Path | None = None,
    strategy: MediaAcquisitionStrategy | None = None,
    skip_ingested: bool = True,
    force: bool = False,
    state_path: str | Path | None = None,
) -> list[AcquireResult]:
    """
    Resolve a Douyin video or account URL, acquire up to ``limit`` videos.

    Returns local validated media paths wrapped in ``AcquireResult``.
    """
    expanded = expand_douyin_url(url)
    reject_if_note(expanded)
    target = resolve_douyin_url(expanded)
    metas = discover_videos(target, limit=limit if target.kind == "account" else 1)
    if not metas:
        raise DouyinSourceError(f"No Douyin videos discovered for {url!r}")

    engine = strategy or get_default_strategy()
    base = Path(out_dir) if out_dir else (config.TEMP_DIR / "douyin")
    base.mkdir(parents=True, exist_ok=True)
    state = Path(state_path) if state_path else None

    results: list[AcquireResult] = []
    for meta in metas:
        if (
            skip_ingested
            and not force
            and target.kind == "account"
            and meta.video_id
            and meta.video_id != "unknown"
            and was_ingested(meta.video_id, path=state)
        ):
            logger.info("Skip already-ingested Douyin id=%s", meta.video_id)
            continue
        work = base / (meta.video_id or "item")
        work.mkdir(parents=True, exist_ok=True)

        max_dur = config.MAX_VIDEO_DURATION_S
        if max_dur > 0 and meta.duration_s is not None and meta.duration_s > max_dur:
            raise DouyinSourceError(
                f"Video Douyin dài {meta.duration_s:.1f}s, vượt quá giới hạn cho phép {max_dur:.0f}s "
                f"(tối đa {int(max_dur // 60)} phút). Vui lòng chọn clip ngắn hơn."
            )

        acquired = engine.acquire(meta, work_dir=work)
        if acquired.meta.video_id and acquired.meta.video_id != "unknown":
            mark_ingested(acquired.meta.video_id, path=state)
        results.append(acquired)
        if target.kind == "video":
            break
        if len(results) >= max(1, int(limit)):
            break

    if not results:
        raise DouyinSourceError(
            "Video Douyin này đã ingest trước đó (dedupe). "
            "Tick 'Tải lại' trên UI hoặc dùng --douyin-force trên CLI."
        )
    return results


def acquire_video_meta(
    meta: DouyinVideoMeta,
    *,
    out_dir: str | Path | None = None,
    strategy: MediaAcquisitionStrategy | None = None,
    skip_ingested: bool = True,
    force: bool = False,
    state_path: str | Path | None = None,
) -> AcquireResult:
    """Download one discovered video into ``out_dir``."""
    if (
        skip_ingested
        and not force
        and meta.video_id
        and meta.video_id != "unknown"
        and was_ingested(meta.video_id, path=Path(state_path) if state_path else None)
    ):
        raise DouyinSourceError(
            f"Video Douyin {meta.video_id} đã ingest (dedupe)."
        )

    engine = strategy or get_default_strategy()
    base = Path(out_dir) if out_dir else (config.TEMP_DIR / "douyin")
    base.mkdir(parents=True, exist_ok=True)
    state = Path(state_path) if state_path else None
    work = base / (meta.video_id or "item")
    work.mkdir(parents=True, exist_ok=True)

    max_dur = config.MAX_VIDEO_DURATION_S
    if max_dur > 0 and meta.duration_s is not None and meta.duration_s > max_dur:
        raise DouyinSourceError(
            f"Video Douyin dài {meta.duration_s:.1f}s, vượt quá giới hạn cho phép {max_dur:.0f}s "
            f"(tối đa {int(max_dur // 60)} phút). Vui lòng chọn clip ngắn hơn."
        )

    acquired = engine.acquire(meta, work_dir=work)
    if acquired.meta.video_id and acquired.meta.video_id != "unknown":
        mark_ingested(acquired.meta.video_id, path=state)
    return acquired
