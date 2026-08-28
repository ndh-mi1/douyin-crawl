"""Daily Douyin channel feed: bottom-up catalog, sequential ingest + pipeline."""

from __future__ import annotations

import hashlib
import json
import logging
import re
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


def _clean_channel_urls(raw: Any) -> list[str]:
    """Accept a list, a single URL, or a textarea blob; keep order, drop repeats."""
    if isinstance(raw, str):
        candidates = raw.replace(",", "\n").splitlines()
    elif isinstance(raw, (list, tuple)):
        candidates = [str(x) for x in raw]
    else:
        candidates = []

    seen: set[str] = set()
    urls: list[str] = []
    for candidate in candidates:
        url = str(candidate or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        urls.append(url)
    return urls[: max(1, int(config.FEED_MAX_CHANNELS))]


def channel_id_for(url: str) -> str:
    """Stable short id from a channel URL, used in routes and job artifacts."""
    tail = str(url or "").strip().rstrip("/").split("/")[-1] or "kenh"
    slug = re.sub(r"[^A-Za-z0-9_-]+", "", tail)[:24]
    digest = hashlib.sha1(str(url or "").strip().encode("utf-8")).hexdigest()[:6]
    return f"{slug}-{digest}" if slug else digest


@dataclass
class ChannelConfig:
    """One Douyin channel and how its videos should be produced."""

    url: str = ""
    name: str = ""
    daily_limit: int = 3
    audio_mode: str = "duck"
    quality_preset: str = "quality"
    gemini_polish: bool = True
    pause_for_review: bool = False
    enabled: bool = True

    @property
    def channel_id(self) -> str:
        return channel_id_for(self.url)

    @property
    def label(self) -> str:
        if self.name.strip():
            return self.name.strip()
        tail = self.url.rstrip("/").split("/")[-1]
        return tail[:24] or self.url

    @classmethod
    def from_dict(cls, data: dict[str, Any], defaults: dict[str, Any] | None = None) -> ChannelConfig:
        base = defaults or {}

        def pick(key: str, fallback: Any) -> Any:
            if data.get(key) is not None:
                return data.get(key)
            if base.get(key) is not None:
                return base.get(key)
            return fallback

        return cls(
            url=str(data.get("url") or "").strip(),
            name=str(data.get("name") or "").strip()[:60],
            daily_limit=max(1, min(10, int(pick("daily_limit", config.FEED_DAILY_LIMIT) or config.FEED_DAILY_LIMIT))),
            audio_mode=str(pick("audio_mode", "duck") or "duck").strip(),
            quality_preset=str(pick("quality_preset", "quality") or "quality").strip(),
            gemini_polish=bool(pick("gemini_polish", True)),
            pause_for_review=bool(pick("pause_for_review", False)),
            enabled=bool(data.get("enabled", True)),
        )


@dataclass
class FeedConfig:
    channels: list[ChannelConfig] = field(default_factory=list)
    catalog_limit: int = 100
    enabled: bool = True

    @property
    def channel_urls(self) -> list[str]:
        return [c.url for c in self.channels]

    @property
    def channel_url(self) -> str:
        """First channel, for callers and files from the single-channel era."""
        return self.channels[0].url if self.channels else ""

    def channel_by_id(self, channel_id: str) -> ChannelConfig | None:
        for channel in self.channels:
            if channel.channel_id == channel_id:
                return channel
        return None

    def channel_by_url(self, url: str) -> ChannelConfig | None:
        wanted = str(url or "").strip()
        for channel in self.channels:
            if channel.url == wanted:
                return channel
        return None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FeedConfig:
        # Older files carried one setting for every channel; use them as defaults
        # so upgrading does not silently change how existing channels are made.
        defaults = {
            key: data.get(key)
            for key in (
                "daily_limit",
                "audio_mode",
                "quality_preset",
                "gemini_polish",
                "pause_for_review",
            )
            if data.get(key) is not None
        }

        raw_channels = data.get("channels")
        channels: list[ChannelConfig] = []
        seen: set[str] = set()
        if isinstance(raw_channels, list):
            for item in raw_channels:
                if isinstance(item, dict):
                    channel = ChannelConfig.from_dict(item, defaults)
                elif isinstance(item, str):
                    channel = ChannelConfig.from_dict({"url": item}, defaults)
                else:
                    continue
                if channel.url and channel.url not in seen:
                    seen.add(channel.url)
                    channels.append(channel)

        if not channels:
            urls = _clean_channel_urls(data.get("channel_urls")) or _clean_channel_urls(
                data.get("channel_url")
            )
            channels = [ChannelConfig.from_dict({"url": u}, defaults) for u in urls]

        return cls(
            channels=channels[: max(1, int(config.FEED_MAX_CHANNELS))],
            catalog_limit=max(10, min(200, int(data.get("catalog_limit") or config.FEED_CATALOG_LIMIT))),
            enabled=bool(data.get("enabled", True)),
        )


@dataclass
class ChannelProgress:
    """Where the feed has got to inside one channel's catalog."""

    catalog: list[dict[str, Any]] = field(default_factory=list)
    # Video ids that actually produced an MP4. A cursor alone used to mark a
    # video consumed the moment it was picked, so a crashed clip was skipped
    # forever and the "còn chờ" count no longer matched reality.
    completed: list[str] = field(default_factory=list)
    # Failed attempts per video id; a clip is retried on the next run until it
    # hits FEED_MAX_ATTEMPTS, then it stops blocking the queue.
    attempts: dict[str, int] = field(default_factory=dict)
    cursor: int = 0
    last_error: str | None = None

    def is_done(self, video_id: str) -> bool:
        """
        Finished means an MP4 exists, not merely that the clip was picked.

        The file is checked too, so state written before this bookkeeping
        existed still lines up, and deleting an MP4 puts the clip back in the
        queue instead of leaving a phantom "done".
        """
        if not video_id:
            return False
        if video_id in self.completed:
            return True
        return (config.OUTPUT_DIR / f"{video_id}_vi.mp4").is_file()

    def is_exhausted(self, video_id: str) -> bool:
        max_tries = max(1, int(getattr(config, "FEED_MAX_ATTEMPTS", 2)))
        return int(self.attempts.get(video_id, 0)) >= max_tries

    def record_result(self, video_id: str, *, ok: bool) -> None:
        if not video_id:
            return
        if ok:
            self.attempts.pop(video_id, None)
            if video_id not in self.completed:
                self.completed.append(video_id)
            return
        self.attempts[video_id] = int(self.attempts.get(video_id, 0)) + 1

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChannelProgress:
        catalog = data.get("catalog")
        if not isinstance(catalog, list):
            catalog = []
        done = data.get("completed")
        if not isinstance(done, list):
            done = []
        tries = data.get("attempts")
        if not isinstance(tries, dict):
            tries = {}
        return cls(
            catalog=[dict(x) for x in catalog if isinstance(x, dict)],
            completed=[str(x) for x in done if str(x)],
            attempts={str(k): int(v or 0) for k, v in tries.items()},
            cursor=max(0, int(data.get("cursor") or 0)),
            last_error=data.get("last_error"),
        )


@dataclass
class FeedState:
    channels: dict[str, ChannelProgress] = field(default_factory=dict)
    last_run_date: str | None = None
    last_run_job_ids: list[str] = field(default_factory=list)
    last_error: str | None = None
    updated_at: str | None = None

    def progress_for(self, url: str) -> ChannelProgress:
        return self.channels.setdefault(url, ChannelProgress())

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FeedState:
        raw_channels = data.get("channels")
        channels: dict[str, ChannelProgress] = {}
        if isinstance(raw_channels, dict):
            for url, payload in raw_channels.items():
                if isinstance(payload, dict):
                    channels[str(url)] = ChannelProgress.from_dict(payload)
        jobs = data.get("last_run_job_ids")
        if not isinstance(jobs, list):
            jobs = []
        return cls(
            channels=channels,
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


def add_channel(url: str, **settings: Any) -> ChannelConfig:
    """Add a channel, or update it when the URL is already configured."""
    clean = str(url or "").strip()
    if not clean:
        raise DouyinSourceError("Chưa nhập link kênh.")

    cfg = load_feed_config()
    existing = cfg.channel_by_url(clean)
    if existing:
        return update_channel(existing.channel_id, **settings)

    if len(cfg.channels) >= int(config.FEED_MAX_CHANNELS):
        raise DouyinSourceError(
            f"Tối đa {config.FEED_MAX_CHANNELS} kênh. Xoá bớt kênh cũ trước."
        )

    channel = ChannelConfig.from_dict({"url": clean, **settings})
    cfg.channels.append(channel)
    save_feed_config(cfg)
    return channel


def update_channel(channel_id: str, **settings: Any) -> ChannelConfig:
    cfg = load_feed_config()
    channel = cfg.channel_by_id(channel_id)
    if channel is None:
        raise DouyinSourceError("Không tìm thấy kênh.")

    payload = {**asdict(channel), **{k: v for k, v in settings.items() if v is not None}}
    payload["url"] = channel.url  # URL is the identity; renaming happens via name
    updated = ChannelConfig.from_dict(payload)
    cfg.channels = [updated if c.channel_id == channel_id else c for c in cfg.channels]
    save_feed_config(cfg)
    return updated


def remove_channel(channel_id: str) -> bool:
    cfg = load_feed_config()
    channel = cfg.channel_by_id(channel_id)
    if channel is None:
        return False

    cfg.channels = [c for c in cfg.channels if c.channel_id != channel_id]
    save_feed_config(cfg)

    state = load_feed_state()
    if state.channels.pop(channel.url, None) is not None:
        save_feed_state(state)
    return True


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


def refresh_catalog(cfg: FeedConfig, channel_url: str | None = None) -> FeedState:
    """Rebuild one channel's catalog. Defaults to the first configured channel."""
    raw = (channel_url or cfg.channel_url or "").strip()
    url = extract_douyin_url(raw) or raw
    if not url:
        raise DouyinSourceError("Chưa cấu hình link kênh Douyin.")
    expanded = expand_douyin_url(url)
    reject_if_note(expanded)
    metas = discover_account_catalog(expanded, limit=cfg.catalog_limit)

    state = load_feed_state()
    progress = state.progress_for(raw)
    progress.catalog = [
        {
            "video_id": m.video_id,
            "title": m.title,
            "webpage_url": m.webpage_url,
            "duration_s": m.duration_s,
        }
        for m in metas
    ]
    progress.cursor = 0
    progress.last_error = None
    state.last_error = None
    save_feed_state(state)
    return state


def refresh_all_catalogs(cfg: FeedConfig) -> FeedState:
    """Refresh every configured channel; one bad channel must not hide the rest."""
    if not cfg.channels:
        raise DouyinSourceError("Chưa cấu hình link kênh Douyin.")
    state = load_feed_state()
    for url in cfg.channel_urls:
        try:
            state = refresh_catalog(cfg, url)
        except (AppError, DouyinSourceError) as exc:
            state = load_feed_state()
            state.progress_for(url).last_error = str(exc)
            save_feed_state(state)
            logger.error("Catalog refresh failed for %s: %s", url, exc)
    return state


def _meta_from_catalog_row(row: dict[str, Any]) -> DouyinVideoMeta:
    return DouyinVideoMeta(
        video_id=str(row.get("video_id") or ""),
        webpage_url=str(row.get("webpage_url") or ""),
        title=row.get("title"),
        duration_s=row.get("duration_s"),
    )


def pick_next_metas(
    cfg: FeedConfig,
    state: FeedState,
    channel_url: str | None = None,
    limit: int | None = None,
) -> list[DouyinVideoMeta]:
    """Pick up to the channel's daily limit of videos, from cursor upward."""
    url = (channel_url or cfg.channel_url or "").strip()
    progress = state.progress_for(url)
    channel = cfg.channel_by_url(url)
    daily_limit = limit or (channel.daily_limit if channel else config.FEED_DAILY_LIMIT)

    picked: list[DouyinVideoMeta] = []
    for row in progress.catalog:
        if len(picked) >= daily_limit:
            break
        vid = str(row.get("video_id") or "")
        if not vid or vid == "unknown":
            continue
        # Downloaded-but-unfinished clips must come back: only a real MP4 or a
        # run out of retries takes a video off the queue.
        if progress.is_done(vid) or progress.is_exhausted(vid):
            continue
        picked.append(_meta_from_catalog_row(row))
    progress.cursor = len(progress.completed)
    save_feed_state(state)
    return picked


def _catalog_rows(progress: ChannelProgress) -> list[dict[str, Any]]:
    rows = []
    for i, row in enumerate(progress.catalog):
        vid = str(row.get("video_id") or "")
        done = progress.is_done(vid)
        rows.append(
            {
                **row,
                "index": i,
                "done": done,
                "attempts": int(progress.attempts.get(vid, 0)),
                "exhausted": progress.is_exhausted(vid),
                # Downloaded, which is not the same as finished.
                "ingested": was_ingested(vid) if vid else False,
                "below_cursor": done,
            }
        )
    return rows


def feed_status_dict() -> dict[str, Any]:
    cfg = load_feed_config()
    state = load_feed_state()

    channels = []
    for channel in cfg.channels:
        progress = state.channels.get(channel.url, ChannelProgress())
        rows = _catalog_rows(progress)
        channels.append(
            {
                **asdict(channel),
                "id": channel.channel_id,
                "label": channel.label,
                "cursor": progress.cursor,
                "catalog_count": len(progress.catalog),
                "remaining": sum(
                    1 for r in rows if not r["done"] and not r["exhausted"]
                ),
                "failed_count": sum(1 for r in rows if r["exhausted"]),
                "last_error": progress.last_error,
                "catalog": rows,
            }
        )

    payload = asdict(cfg)
    payload["channel_url"] = cfg.channel_url
    payload["channel_urls"] = cfg.channel_urls
    first = channels[0] if channels else None
    return {
        "config": payload,
        "state": {
            "cursor": first["cursor"] if first else 0,
            "catalog_count": sum(c["catalog_count"] for c in channels),
            "last_run_date": state.last_run_date,
            "last_run_job_ids": state.last_run_job_ids,
            "last_error": state.last_error,
            "updated_at": state.updated_at,
            "today": _today_key(),
            "ran_today": state.last_run_date == _today_key(),
        },
        "busy": _feed_lock.locked(),
        "channels": channels,
        # Kept flat for the single-channel view; equals the first channel.
        "catalog": first["catalog"] if first else [],
        "gemini_configured": bool((config.GEMINI_API_KEY or "").strip()),
    }


def _preset_model(preset: str) -> str | None:
    p = (preset or "").strip().lower()
    if p in {"fast", "nhanh"}:
        return "small"
    if p in {"quality", "xịn", "xin"}:
        return "medium"
    return None


def _preset_artifacts(preset: str) -> dict[str, str]:
    """Same knobs the Web UI presets set, so feed output matches manual runs."""
    p = (preset or "").strip().lower()
    if p in {"fast", "nhanh"}:
        return {
            "whisper_beam": str(config.WHISPER_BEAM_SIZE_FAST),
            "whisper_vad": "0",
            "skip_gemini_polish": "true",
            "cover_old_subs": "0",
            "quality_preset": "fast",
        }
    if p in {"quality", "xịn", "xin"}:
        return {
            "whisper_beam": str(config.WHISPER_BEAM_SIZE_QUALITY),
            "tts_edge_rate": config.TTS_EDGE_RATE_QUALITY,
            "quality_preset": "quality",
        }
    return {
        "whisper_beam": str(config.WHISPER_BEAM_SIZE),
        "cover_old_subs": "0",
        "quality_preset": p or "standard",
    }


def _record_channel_result(url: str, video_id: str, *, ok: bool) -> None:
    """Persist one clip's outcome immediately, so a crash cannot lose it."""
    if not video_id:
        return
    state = load_feed_state()
    state.progress_for(url).record_result(video_id, ok=ok)
    save_feed_state(state)


def _metas_for_channel(cfg: FeedConfig, url: str) -> list[DouyinVideoMeta]:
    """Videos due for one channel, refreshing its catalog when exhausted."""
    state = load_feed_state()
    if not state.progress_for(url).catalog:
        state = refresh_catalog(cfg, url)

    metas = pick_next_metas(cfg, state, url)
    if metas:
        return metas

    state = refresh_catalog(cfg, url)
    return pick_next_metas(cfg, state, url)


def run_channel_feed(
    *, force: bool = False, only_channel_id: str = ""
) -> dict[str, Any]:
    """
    Download + pipeline each channel's daily quota sequentially (bottom-up).

    ``only_channel_id`` runs a single channel, which is what the per-channel
    page uses. Returns a summary dict; never raises for one bad channel.
    """
    if not _feed_lock.acquire(blocking=False):
        return {"status": "busy", "message": "Feed đang chạy."}

    job_ids: list[str] = []
    errors: list[str] = []
    try:
        cfg = load_feed_config()
        if not cfg.enabled:
            return {"status": "disabled", "message": "Feed tắt trong cấu hình."}
        if not cfg.channels:
            return {"status": "error", "message": "Chưa có link kênh."}

        state = load_feed_state()
        today = _today_key()
        if not force and state.last_run_date == today:
            return {
                "status": "skipped",
                "message": "Hôm nay đã chạy feed.",
                "last_run_job_ids": state.last_run_job_ids,
            }

        wanted = (only_channel_id or "").strip()
        targets = [c for c in cfg.channels if c.enabled]
        if wanted:
            targets = [c for c in targets if c.channel_id == wanted]
            if not targets:
                return {"status": "error", "message": "Không tìm thấy kênh."}

        gemini_key_ok = bool((config.GEMINI_API_KEY or "").strip())
        per_channel: list[dict[str, Any]] = []

        for channel in targets:
            url = channel.url
            dub, replace_audio, duck_original, keep_music = _audio_flags(channel.audio_mode)
            artifacts = _preset_artifacts(channel.quality_preset)
            gemini = channel.gemini_polish and gemini_key_ok
            channel_jobs: list[str] = []
            channel_errors: list[str] = []
            try:
                metas = _metas_for_channel(cfg, url)
            except (AppError, DouyinSourceError) as exc:
                msg = str(exc)
                errors.append(f"{url}: {msg}")
                state = load_feed_state()
                state.progress_for(url).last_error = msg
                save_feed_state(state)
                per_channel.append(
                    {
                        "url": url,
                        "id": channel.channel_id,
                        "label": channel.label,
                        "processed": 0,
                        "errors": [msg],
                    }
                )
                logger.error("Feed channel failed %s: %s", url, msg)
                continue

            for meta in metas:
                vid = str(meta.video_id or "")
                try:
                    # Forced: a retry means the media was already downloaded on
                    # the failed run, and dedupe would otherwise refuse it.
                    acquired = acquire_video_meta(meta, skip_ingested=False, force=True)
                    stem = f"dy_{meta.video_id or acquired.local_path.stem}"[:80]
                    result = run_pipeline(
                        acquired.local_path,
                        dub=dub,
                        keep_music=keep_music,
                        replace_audio=replace_audio,
                        duck_original=duck_original,
                        model=_preset_model(channel.quality_preset),
                        job_id=make_job_id(stem),
                        pause_for_review=channel.pause_for_review,
                        gemini_polish=gemini,
                        artifacts={
                            **artifacts,
                            "feed_channel_url": url,
                            "feed_channel_id": channel.channel_id,
                            "feed_channel_name": channel.label,
                            "douyin_video_id": str(meta.video_id or ""),
                            "douyin_url": str(meta.webpage_url or ""),
                            "douyin_title": str(meta.title or "")[:200],
                            "source_kind": "douyin",
                        },
                    )
                    channel_jobs.append(result.job_id)
                    job_ids.append(result.job_id)
                    _record_channel_result(url, vid, ok=True)
                    logger.info(
                        "Feed completed job %s for %s (%s)",
                        result.job_id,
                        meta.video_id,
                        url,
                    )
                except (AppError, DouyinSourceError) as exc:
                    msg = str(exc)
                    channel_errors.append(msg)
                    errors.append(f"{url}: {msg}")
                    _record_channel_result(url, vid, ok=False)
                    logger.error("Feed item failed %s: %s", meta.video_id, msg)
                except Exception as exc:  # noqa: BLE001
                    msg = str(exc)
                    channel_errors.append(msg)
                    errors.append(f"{url}: {msg}")
                    _record_channel_result(url, vid, ok=False)
                    logger.exception("Feed item crashed %s", meta.video_id)

            per_channel.append(
                {
                    "url": url,
                    "id": channel.channel_id,
                    "label": channel.label,
                    "processed": len(channel_jobs),
                    "job_ids": channel_jobs,
                    "errors": channel_errors,
                }
            )

        state = load_feed_state()
        state.last_run_date = today
        state.last_run_job_ids = job_ids
        state.last_error = errors[0] if errors else None
        save_feed_state(state)

        return {
            "status": "ok",
            "processed": len(job_ids),
            "job_ids": job_ids,
            "channels": per_channel,
            "errors": errors,
        }
    finally:
        _feed_lock.release()


def run_channel_feed_if_needed() -> dict[str, Any] | None:
    cfg = load_feed_config()
    if not cfg.enabled or not cfg.channels:
        return None
    state = load_feed_state()
    if state.last_run_date == _today_key():
        return None
    return run_channel_feed(force=False)
