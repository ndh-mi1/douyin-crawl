"""Discover Douyin videos for an account or single URL."""

from __future__ import annotations

import logging

import config
from core.douyin_source.strategies.ytdlp import extract_flat_entries
from core.douyin_source.types import DouyinVideoMeta, ResolvedTarget
from core.errors import DouyinSourceError

logger = logging.getLogger(__name__)


def list_account_videos(url: str, *, limit: int) -> list[DouyinVideoMeta]:
    """
    List a channel's newest videos, newest first.

    Prefers the browser strategy: yt-dlp has no Douyin user-page extractor, so
    it fails with "Unsupported URL" on every profile link. yt-dlp stays as a
    fallback in case a future release adds one back.
    """
    limit = max(1, int(limit))
    if config.DOUYIN_LIST_STRATEGY == "browser":
        from core.douyin_source.strategies.browser import list_channel_videos

        try:
            return list_channel_videos(url, limit=limit)
        except DouyinSourceError as exc:
            logger.warning("Browser listing failed, trying yt-dlp: %s", exc)
            try:
                return extract_flat_entries(url, limit=limit)
            except DouyinSourceError:
                raise exc from None

    return extract_flat_entries(url, limit=limit)


def discover_videos(
    target: ResolvedTarget,
    *,
    limit: int = 4,
    order: str = "default",
) -> list[DouyinVideoMeta]:
    """
    Return up to ``limit`` video metas for the resolved target.

    Uses yt-dlp flat playlist listing for account URLs; single-video targets
    return one meta (possibly with id filled later at acquire time).
    """
    limit = max(1, int(limit))
    if target.kind == "video":
        if target.video_id:
            return [
                DouyinVideoMeta(
                    video_id=target.video_id,
                    webpage_url=target.raw_url,
                )
            ]
        # Short share links (v.douyin.com/…) — skip flat listing (often needs
        # cookies just to parse JSON). Acquire downloads the URL directly.
        return [
            DouyinVideoMeta(
                video_id="unknown",
                webpage_url=target.raw_url,
            )
        ]

    if target.kind == "account":
        metas = list_account_videos(target.raw_url, limit=limit)
        if (order or "").strip().lower() in {"bottom_up", "bottom-up", "reverse"}:
            metas.reverse()
        return metas

    raise DouyinSourceError(f"Unsupported Douyin target kind: {target.kind!r}")


def discover_account_catalog(
    url: str,
    *,
    limit: int = 100,
) -> list[DouyinVideoMeta]:
    """
    List account videos bottom-up (oldest in fetched window first).

    Fetches up to ``limit`` newest entries then reverses so processing starts
    from the bottom of the profile upward.
    """
    from core.douyin_source.resolver import resolve_douyin_url

    target = resolve_douyin_url(url)
    if target.kind != "account":
        raise DouyinSourceError("Catalog chỉ áp dụng link kênh/tài khoản Douyin.")
    metas = list_account_videos(target.raw_url, limit=max(10, int(limit)))
    metas.reverse()
    return metas
