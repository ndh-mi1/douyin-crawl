"""Daily Douyin channel feed: bottom-up catalog, sequential ingest + pipeline."""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import config
from core.douyin_source.discovery import discover_account_catalog
from core.douyin_source.resolver import expand_douyin_url, extract_douyin_url, reject_if_note
from core.douyin_source.service import acquire_video_meta
from core.douyin_source.state import was_ingested
from core.douyin_source.types import DouyinVideoMeta
from core.errors import AppError, DouyinSourceError
from core.pipeline import make_job_id, run_pipeline

logger = logging.getLogger(__name__)

_feed_lock = threading.Lock()


def _config_path() -> Path:
    return Path(config.FEED_CONFIG_FILE)


def _state_path() -> Path:
    return Path(config.FEED_STATE_FILE)


@dataclass
class FeedConfig:
    channel_url: str = ""
    daily_limit: int = 4
    catalog_limit: int = 100
    enabled: bool = True
    pause_for_review: bool = False
    gemini_polish: bool = True
    audio_mode: str = "keep_music"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FeedConfig:
        return cls(
            channel_url=str(data.get("channel_url") or "").strip(),
            daily_limit=max(1, min(10, int(data.get("daily_limit") or config.FEED_DAILY_LIMIT))),
            catalog_limit=max(10, min(200, int(data.get("catalog_limit") or config.FEED_CATALOG_LIMIT))),
            enabled=bool(data.get("enabled", True)),
            pause_for_review=bool(data.get("pause_for_review", False)),
            gemini_polish=bool(data.get("gemini_polish", True)),
            audio_mode=str(data.get("audio_mode") or "keep_music").strip() or "keep_music",
        )


@dataclass
class FeedState:
    catalog: list[dict[str, Any]] = field(default_factory=list)
    cursor: int = 0
    last_run_date: str | None = None
    last_run_job_ids: list[str] = field(default_factory=list)
    last_error: str | None = None
    updated_at: str | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FeedState:
        catalog = data.get("catalog")
        if not isinstance(catalog, list):
            catalog = []
        jobs = data.get("last_run_job_ids")
        if not isinstance(jobs, list):
            jobs = []
        return cls(
            catalog=[dict(x) for x in catalog if isinstance(x, dict)],
            cursor=max(0, int(data.get("cursor") or 0)),
            last_run_date=data.get("last_run_date"),
            last_run_job_ids=[str(x) for x in jobs],
            last_error=data.get("last_error"),
            updated_at=data.get("updated_at"),
        )


def load_feed_config() -> FeedConfig:
    path = _config_path()
    if not path.is_file():
        return FeedConfig()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return FeedConfig()
    if not isinstance(raw, dict):
        return FeedConfig()
    return FeedConfig.from_dict(raw)


def save_feed_config(cfg: FeedConfig) -> Path:
    path = _config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(asdict(cfg), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path.resolve()


def load_feed_state() -> FeedState:
    path = _state_path()
    if not path.is_file():
        return FeedState()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return FeedState()
    if not isinstance(raw, dict):
        return FeedState()
    return FeedState.from_dict(raw)


def save_feed_state(state: FeedState) -> Path:
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(state)
    payload["updated_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path.resolve()


def _today_key() -> str:
    return date.today().isoformat()


def _audio_flags(mode: str) -> tuple[bool, bool, bool, bool]:
    m = (mode or "keep_music").strip().lower()
    if m in {"subs", "subtitle", "subtitles", "none"}:
        return False, False, False, False
    if m in {"replace", "replace_audio"}:
        return True, True, False, False
    if m in {"duck", "duck_original"}:
        return True, False, True, False
    return True, False, False, True


def refresh_catalog(cfg: FeedConfig) -> FeedState:
    url = extract_douyin_url(cfg.channel_url) or cfg.channel_url.strip()
    if not url:
        raise DouyinSourceError("Chưa cấu hình link kênh Douyin.")
    expanded = expand_douyin_url(url)
    reject_if_note(expanded)
    metas = discover_account_catalog(expanded, limit=cfg.catalog_limit)
    state = load_feed_state()
    state.catalog = [
        {
            "video_id": m.video_id,
            "title": m.title,
            "webpage_url": m.webpage_url,
            "duration_s": m.duration_s,
        }
        for m in metas
    ]
    state.cursor = 0
    state.last_error = None
    save_feed_state(state)
    return state


def _meta_from_catalog_row(row: dict[str, Any]) -> DouyinVideoMeta:
    return DouyinVideoMeta(
        video_id=str(row.get("video_id") or ""),
        webpage_url=str(row.get("webpage_url") or ""),
        title=row.get("title"),
        duration_s=row.get("duration_s"),
    )


def pick_next_metas(cfg: FeedConfig, state: FeedState) -> list[DouyinVideoMeta]:
    """Pick up to ``daily_limit`` videos from cursor upward (bottom-up catalog)."""
    picked: list[DouyinVideoMeta] = []
    idx = state.cursor
    catalog = state.catalog
    while idx < len(catalog) and len(picked) < cfg.daily_limit:
        row = catalog[idx]
        vid = str(row.get("video_id") or "")
        idx += 1
        if not vid or vid == "unknown":
            continue
        if was_ingested(vid):
            continue
        picked.append(_meta_from_catalog_row(row))
    state.cursor = idx
    save_feed_state(state)
    return picked


def feed_status_dict() -> dict[str, Any]:
    cfg = load_feed_config()
    state = load_feed_state()
    busy = _feed_lock.locked()
    catalog_rows = []
    for i, row in enumerate(state.catalog):
        vid = str(row.get("video_id") or "")
        ingested = was_ingested(vid) if vid else False
        catalog_rows.append(
            {
                **row,
                "index": i,
                "ingested": ingested,
                "below_cursor": i < state.cursor,
            }
        )
    return {
        "config": asdict(cfg),
        "state": {
            "cursor": state.cursor,
            "catalog_count": len(state.catalog),
            "last_run_date": state.last_run_date,
            "last_run_job_ids": state.last_run_job_ids,
            "last_error": state.last_error,
            "updated_at": state.updated_at,
            "today": _today_key(),
            "ran_today": state.last_run_date == _today_key(),
        },
        "busy": busy,
        "catalog": catalog_rows,
        "gemini_configured": bool((config.GEMINI_API_KEY or "").strip()),
    }


def run_channel_feed(*, force: bool = False) -> dict[str, Any]:
    """
    Download + pipeline up to ``daily_limit`` videos sequentially (bottom-up).

    Returns summary dict; raises if lock not acquired and not forced wait.
    """
    if not _feed_lock.acquire(blocking=False):
        return {"status": "busy", "message": "Feed đang chạy."}

    job_ids: list[str] = []
    errors: list[str] = []
    try:
        cfg = load_feed_config()
        if not cfg.enabled:
            return {"status": "disabled", "message": "Feed tắt trong cấu hình."}
        if not cfg.channel_url.strip():
            return {"status": "error", "message": "Chưa có link kênh."}

        state = load_feed_state()
        today = _today_key()
        if not force and state.last_run_date == today:
            return {
                "status": "skipped",
                "message": "Hôm nay đã chạy feed.",
                "last_run_job_ids": state.last_run_job_ids,
            }

        if not state.catalog:
            state = refresh_catalog(cfg)

        metas = pick_next_metas(cfg, state)
        if not metas:
            try:
                state = refresh_catalog(cfg)
                metas = pick_next_metas(cfg, state)
            except DouyinSourceError as exc:
                state.last_error = str(exc)
                save_feed_state(state)
                return {"status": "error", "message": str(exc)}

        if not metas:
            return {
                "status": "empty",
                "message": "Không còn video mới trong catalog (đã ingest hết hoặc hết danh sách).",
            }

        dub, replace_audio, duck_original, keep_music = _audio_flags(cfg.audio_mode)
        gemini = cfg.gemini_polish and bool((config.GEMINI_API_KEY or "").strip())

        for meta in metas:
            try:
                acquired = acquire_video_meta(meta, skip_ingested=True)
                stem = f"dy_{meta.video_id or acquired.local_path.stem}"[:80]
                job_id = make_job_id(stem)
                result = run_pipeline(
                    acquired.local_path,
                    dub=dub,
                    keep_music=keep_music,
                    replace_audio=replace_audio,
                    duck_original=duck_original,
                    job_id=job_id,
                    pause_for_review=cfg.pause_for_review,
                    gemini_polish=gemini,
                )
                job_ids.append(result.job_id)
                logger.info("Feed completed job %s for %s", result.job_id, meta.video_id)
            except (AppError, DouyinSourceError) as exc:
                msg = str(exc)
                errors.append(msg)
                logger.error("Feed item failed %s: %s", meta.video_id, msg)
            except Exception as exc:  # noqa: BLE001
                msg = str(exc)
                errors.append(msg)
                logger.exception("Feed item crashed %s", meta.video_id)

        state = load_feed_state()
        state.last_run_date = today
        state.last_run_job_ids = job_ids
        state.last_error = errors[0] if errors else None
        save_feed_state(state)

        return {
            "status": "ok",
            "processed": len(job_ids),
            "job_ids": job_ids,
            "errors": errors,
        }
    finally:
        _feed_lock.release()


def run_channel_feed_if_needed() -> dict[str, Any] | None:
    cfg = load_feed_config()
    if not cfg.enabled or not cfg.channel_url.strip():
        return None
    state = load_feed_state()
    if state.last_run_date == _today_key():
        return None
    return run_channel_feed(force=False)
