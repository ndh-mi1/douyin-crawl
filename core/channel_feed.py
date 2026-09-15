"""Daily Douyin channel feed: bottom-up catalog, sequential ingest + pipeline."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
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
from core.keep_awake import KeepAwake
from core.pipeline import make_job_id, run_pipeline
from core.subtitle import handle_from_name

logger = logging.getLogger(__name__)

_feed_lock = threading.Lock()
_feed_busy_detail: str = ""
# Bookkeeping is a read-modify-write of one JSON file. With several clips in
# flight, two threads reading the same state would each save their own copy and
# the later write would silently drop the other clip's result.
_state_lock = threading.RLock()


def _config_path() -> Path:
    return Path(config.FEED_CONFIG_FILE)


def _state_path() -> Path:
    return Path(config.FEED_STATE_FILE)


def _clean_url_list(raw: Any, *, max_items: int) -> list[str]:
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
        if len(urls) >= max_items:
            break
    return urls


def _clean_channel_urls(raw: Any) -> list[str]:
    """Legacy: one URL per channel when importing an old multi-line blob."""
    return _clean_url_list(raw, max_items=max(1, int(config.FEED_MAX_CHANNELS)))


def _clean_source_urls(raw: Any) -> list[str]:
    """Douyin user links inside one logical channel."""
    return _clean_url_list(raw, max_items=max(1, int(config.FEED_MAX_SOURCE_URLS)))


def channel_id_for(url: str) -> str:
    """Stable short id from a channel URL, used in routes and job artifacts."""
    tail = str(url or "").strip().rstrip("/").split("/")[-1] or "kenh"
    slug = re.sub(r"[^A-Za-z0-9_-]+", "", tail)[:24]
    digest = hashlib.sha1(str(url or "").strip().encode("utf-8")).hexdigest()[:6]
    return f"{slug}-{digest}" if slug else digest


@dataclass
class ChannelConfig:
    """One logical channel / brand folder and how its videos should be produced."""

    id: str = ""
    url: str = ""
    urls: list[str] = field(default_factory=list)
    name: str = ""
    # Burned at the top of every clip. Empty means derive it from the name.
    handle: str = ""
    avatar: str = ""
    watermark_pos: str = "top_center"
    voice: str = "vi-VN-NamMinhNeural"
    voice_style: str = "default"
    subtitle_preset: str = "classic_white"
    cover_top: float = 0.71
    cover_bottom: float = 0.84
    gemini_api_key: str = ""
    daily_limit: int = 3
    audio_mode: str = "duck"
    quality_preset: str = "quality"
    gemini_polish: bool = True
    pause_for_review: bool = False
    enabled: bool = True
    created_at: str = ""

    def __post_init__(self) -> None:
        if self.urls and not self.url:
            self.url = self.urls[0]
        elif self.url and not self.urls:
            self.urls = [self.url]
        elif self.url and self.urls and self.url not in self.urls:
            self.urls = [self.url, *[u for u in self.urls if u != self.url]]
        if self.urls and self.url != self.urls[0]:
            self.url = self.urls[0]

    @property
    def channel_id(self) -> str:
        if self.id:
            return self.id
        primary = self.url or (self.urls[0] if self.urls else self.name or "kenh")
        return channel_id_for(primary)

    @property
    def label(self) -> str:
        if self.name.strip():
            return self.name.strip()
        primary = self.url or (self.urls[0] if self.urls else "")
        tail = primary.rstrip("/").split("/")[-1]
        return tail[:24] or primary

    @property
    def watermark(self) -> str:
        """The @tag burned onto this channel's videos."""
        manual = self.handle.strip()
        if manual:
            return manual if manual.startswith("@") else f"@{manual}"
        return handle_from_name(self.label)

    @property
    def avatar_path(self) -> Path | None:
        if self.avatar:
            p = Path(self.avatar)
            if p.is_file():
                return p
            cand = config.INPUT_DIR / "avatars" / self.avatar
            if cand.is_file():
                return cand
        cand_png = config.INPUT_DIR / "avatars" / f"{self.channel_id}.png"
        if cand_png.is_file():
            return cand_png
        cand_jpg = config.INPUT_DIR / "avatars" / f"{self.channel_id}.jpg"
        if cand_jpg.is_file():
            return cand_jpg
        return None

    @classmethod
    def from_dict(cls, data: dict[str, Any], defaults: dict[str, Any] | None = None) -> ChannelConfig:
        base = defaults or {}

        def pick(key: str, fallback: Any) -> Any:
            if data.get(key) is not None:
                return data.get(key)
            if base.get(key) is not None:
                return base.get(key)
            return fallback

        raw_urls = data.get("urls")
        if raw_urls is None and data.get("url") is not None:
            raw_urls = data.get("url")
        urls = _clean_source_urls(raw_urls)
        primary = urls[0] if urls else str(data.get("url") or "").strip()

        try:
            c_top = float(pick("cover_top", 0.71))
        except (ValueError, TypeError):
            c_top = 0.71
        try:
            c_bottom = float(pick("cover_bottom", 0.84))
        except (ValueError, TypeError):
            c_bottom = 0.84

        return cls(
            id=str(data.get("id") or "").strip(),
            url=primary,
            urls=urls,
            name=str(data.get("name") or "").strip()[:60],
            handle=str(pick("handle", "") or "").strip()[:40],
            avatar=str(pick("avatar", "") or "").strip(),
            watermark_pos=str(pick("watermark_pos", "top_center") or "top_center").strip(),
            voice=str(pick("voice", "vi-VN-NamMinhNeural") or "vi-VN-NamMinhNeural").strip(),
            voice_style=str(pick("voice_style", "default") or "default").strip(),
            subtitle_preset=str(pick("subtitle_preset", "classic_white") or "classic_white").strip(),
            cover_top=c_top,
            cover_bottom=c_bottom,
            gemini_api_key=str(pick("gemini_api_key", "") or "").strip(),
            daily_limit=max(1, min(10, int(pick("daily_limit", config.FEED_DAILY_LIMIT) or config.FEED_DAILY_LIMIT))),
            audio_mode=str(pick("audio_mode", "duck") or "duck").strip(),
            quality_preset=str(pick("quality_preset", "quality") or "quality").strip(),
            gemini_polish=bool(pick("gemini_polish", True)),
            pause_for_review=bool(pick("pause_for_review", False)),
            enabled=bool(data.get("enabled", True)),
            created_at=str(data.get("created_at") or "").strip(),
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
            if wanted in channel.urls or channel.url == wanted:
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
                if not channel.urls and not channel.name and not channel.id:
                    continue
                key = channel.channel_id
                if key in seen:
                    continue
                seen.add(key)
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
    # Per logical channel — avoids «Chạy kênh B» bị skip/block vì kênh A đã chạy.
    last_run_dates: dict[str, str] = field(default_factory=dict)
    last_run_job_ids: list[str] = field(default_factory=list)
    last_error: str | None = None
    updated_at: str | None = None

    def progress_for(self, url: str) -> ChannelProgress:
        """Legacy: keyed by Douyin URL before multi-source channels."""
        return self.channels.setdefault(url, ChannelProgress())

    def progress_for_channel(self, channel_id: str) -> ChannelProgress:
        return self.channels.setdefault(channel_id, ChannelProgress())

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
        run_dates = data.get("last_run_dates")
        if not isinstance(run_dates, dict):
            run_dates = {}
        return cls(
            channels=channels,
            last_run_date=data.get("last_run_date"),
            last_run_dates={str(k): str(v) for k, v in run_dates.items() if str(v)},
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
    state = FeedState.from_dict(raw)
    return migrate_feed_state(state, load_feed_config())


def save_feed_state(state: FeedState) -> Path:
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(state)
    payload["updated_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path.resolve()


def _merge_progress(into: ChannelProgress, extra: ChannelProgress) -> None:
    seen_ids = {str(r.get("video_id") or "") for r in into.catalog}
    for row in extra.catalog:
        vid = str(row.get("video_id") or "")
        if vid and vid not in seen_ids:
            into.catalog.append(dict(row))
            seen_ids.add(vid)
    for vid in extra.completed:
        if vid and vid not in into.completed:
            into.completed.append(vid)
    for vid, count in extra.attempts.items():
        into.attempts[vid] = max(int(into.attempts.get(vid, 0)), int(count or 0))


def migrate_feed_state(state: FeedState, cfg: FeedConfig) -> FeedState:
    """
    Move URL-keyed progress onto channel_id keys.

    Older builds stored one catalog per Douyin user link even when several links
    belonged to the same logical channel in the UI.
    """
    if not cfg.channels:
        return state

    url_to_channel: dict[str, str] = {}
    for channel in cfg.channels:
        cid = channel.channel_id
        for src in channel.urls:
            url_to_channel[src] = cid

    merged: dict[str, ChannelProgress] = {}
    for key, progress in state.channels.items():
        target = url_to_channel.get(key, key)
        if target in merged:
            _merge_progress(merged[target], progress)
        else:
            merged[target] = progress

    if merged != state.channels:
        state.channels = merged
        save_feed_state(state)
    return state


def progress_for_channel(state: FeedState, channel: ChannelConfig) -> ChannelProgress:
    """Return bookkeeping for one logical channel, including legacy URL keys."""
    cid = channel.channel_id
    if cid in state.channels:
        return state.channels[cid]
    legacy = state.channels.get(channel.url)
    if legacy is not None:
        return legacy
    for src in channel.urls:
        if src in state.channels:
            return state.channels[src]
    return state.progress_for_channel(cid)


def add_channel(url: str = "", urls: list[str] | None = None, name: str = "", **settings: Any) -> ChannelConfig:
    """Add a channel folder / brand profile."""
    clean_urls = _clean_source_urls(urls if urls is not None else url)
    name_clean = str(name or settings.get("name") or "").strip()
    if not clean_urls and not name_clean:
        raise DouyinSourceError("Vui lòng nhập tên kênh hoặc link kênh.")

    cfg = load_feed_config()
    if clean_urls:
        for channel in cfg.channels:
            if set(channel.urls) & set(clean_urls):
                merged = list(dict.fromkeys([*channel.urls, *clean_urls]))
                return update_channel(channel.channel_id, urls=merged, name=name_clean, **settings)

    if len(cfg.channels) >= int(config.FEED_MAX_CHANNELS):
        raise DouyinSourceError(
            f"Tối đa {config.FEED_MAX_CHANNELS} kênh. Xoá bớt kênh cũ trước."
        )

    cid = settings.get("id")
    if not cid:
        if clean_urls:
            cid = channel_id_for(clean_urls[0])
        else:
            slug = re.sub(r"[^A-Za-z0-9_-]+", "", name_clean.lower())[:16] or "kenh"
            digest = hashlib.sha1(f"{name_clean}-{datetime.now(timezone.utc).timestamp()}".encode("utf-8")).hexdigest()[:6]
            cid = f"{slug}-{digest}"

    created_at = datetime.now(timezone.utc).isoformat()
    channel = ChannelConfig.from_dict({
        "id": cid,
        "name": name_clean,
        "urls": clean_urls,
        "url": clean_urls[0] if clean_urls else "",
        "created_at": created_at,
        **settings,
    })
    cfg.channels.append(channel)
    save_feed_config(cfg)
    return channel


def update_channel(channel_id: str, **settings: Any) -> ChannelConfig:
    cfg = load_feed_config()
    channel = cfg.channel_by_id(channel_id)
    if channel is None:
        raise DouyinSourceError("Không tìm thấy kênh.")

    payload = {**asdict(channel), **{k: v for k, v in settings.items() if v is not None}}
    if "urls" in settings or "url" in settings:
        raw = settings.get("urls", settings.get("url", channel.urls))
        urls = _clean_source_urls(raw)
        payload["urls"] = urls
        payload["url"] = urls[0] if urls else ""
    else:
        payload["url"] = channel.url
        payload["urls"] = list(channel.urls)
    updated = ChannelConfig.from_dict(payload)
    cfg.channels = [updated if c.channel_id == channel_id else c for c in cfg.channels]
    save_feed_config(cfg)
    return updated


def _safe_unlink(path: Path) -> bool:
    try:
        if path.is_file():
            path.unlink()
            return True
    except OSError as exc:
        logger.warning("Could not delete file %s: %s", path, exc)
    return False


def _safe_rmtree(path: Path) -> bool:
    try:
        if path.is_dir():
            shutil.rmtree(path)
            return True
    except OSError as exc:
        logger.warning("Could not delete directory %s: %s", path, exc)
    return False


def _path_under(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def purge_channel_media(channel_id: str, channel: ChannelConfig | None = None) -> dict[str, int]:
    """
    Delete finished MP4s, Reels assets, pipeline jobs, and Douyin downloads
    belonging to one logical channel.
    """
    from core.pipeline import read_status

    deleted = {"outputs": 0, "jobs": 0, "sources": 0, "publish_dirs": 0}
    cid = (channel_id or "").strip()
    if not cid:
        return deleted

    state = load_feed_state()
    progress = state.progress_for_channel(cid)
    video_ids: set[str] = set()
    for row in progress.catalog:
        vid = str(row.get("video_id") or "").strip()
        if vid:
            video_ids.add(vid)
    video_ids.update(str(v) for v in progress.completed if str(v))

    output_root = Path(config.OUTPUT_DIR)
    publish_root = Path(config.PUBLISH_DIR)
    jobs_root = Path(config.JOBS_DIR)
    douyin_root = Path(config.TEMP_DIR) / "douyin"

    def _take_output(out: Path) -> None:
        if not out.is_file() or not _path_under(out, output_root):
            return
        if _safe_unlink(out):
            deleted["outputs"] += 1
        pub = publish_root / out.stem
        if _path_under(pub, publish_root) and _safe_rmtree(pub):
            deleted["publish_dirs"] += 1

    if jobs_root.is_dir():
        for job_dir in sorted(jobs_root.iterdir()):
            if not job_dir.is_dir() or not _path_under(job_dir, jobs_root):
                continue
            status_path = job_dir / "status.json"
            if not status_path.is_file():
                continue
            try:
                status = read_status(status_path)
            except Exception:  # noqa: BLE001
                continue
            arts = status.artifacts or {}
            tagged = str(arts.get("feed_channel_id") or "").strip() == cid
            douyin_id = str(arts.get("douyin_video_id") or "").strip()
            if not tagged and douyin_id not in video_ids:
                continue
            if douyin_id:
                video_ids.add(douyin_id)

            if status.output:
                _take_output(Path(status.output))

            cover = str(arts.get("cover") or "").strip()
            if cover:
                cover_path = Path(cover)
                if _path_under(cover_path, publish_root):
                    _safe_unlink(cover_path)
            raw_parts = str(arts.get("parts") or "").strip()
            if raw_parts:
                try:
                    listed = json.loads(raw_parts)
                except json.JSONDecodeError:
                    listed = []
                if isinstance(listed, list):
                    for item in listed:
                        part = Path(str(item))
                        if _path_under(part, publish_root):
                            _safe_unlink(part)

            if _safe_rmtree(job_dir):
                deleted["jobs"] += 1

    for vid in video_ids:
        _take_output(output_root / f"{vid}_vi.mp4")
        src_dir = douyin_root / vid
        if _path_under(src_dir, douyin_root) and _safe_rmtree(src_dir):
            deleted["sources"] += 1

    logger.info("Purged media for channel %s: %s", cid, deleted)
    return deleted


def remove_channel(channel_id: str, *, purge_media: bool = True) -> tuple[bool, dict[str, int]]:
    cfg = load_feed_config()
    channel = cfg.channel_by_id(channel_id)
    if channel is None:
        return False, {}

    deleted: dict[str, int] = {}
    if purge_media:
        deleted = purge_channel_media(channel_id, channel)

    cfg.channels = [c for c in cfg.channels if c.channel_id != channel_id]
    save_feed_config(cfg)

    state = load_feed_state()
    cid = channel.channel_id
    state.last_run_dates.pop(cid, None)
    state.channels.pop(cid, None)
    if channel.url:
        state.channels.pop(channel.url, None)
    for src in channel.urls:
        state.channels.pop(src, None)
    save_feed_state(state)
    return True, deleted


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


def _catalog_row_from_meta(meta: DouyinVideoMeta, *, source_url: str = "") -> dict[str, Any]:
    row = {
        "video_id": meta.video_id,
        "title": meta.title,
        "webpage_url": meta.webpage_url,
        "duration_s": meta.duration_s,
    }
    if source_url:
        row["source_url"] = source_url
    return row


def refresh_catalog_for_channel(cfg: FeedConfig, channel: ChannelConfig) -> FeedState:
    """Rebuild one logical channel's catalog from all configured Douyin users."""
    if not channel.urls:
        raise DouyinSourceError("Chưa cấu hình link kênh Douyin.")

    per_source = max(10, int(cfg.catalog_limit) // max(1, len(channel.urls)))
    merged: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    errors: list[str] = []

    for raw in channel.urls:
        url = extract_douyin_url(raw) or raw.strip()
        if not url:
            continue
        try:
            expanded = expand_douyin_url(url)
            reject_if_note(expanded)
            metas = discover_account_catalog(expanded, limit=per_source)
            for meta in metas:
                vid = str(meta.video_id or "")
                if not vid or vid in seen_ids:
                    continue
                seen_ids.add(vid)
                merged.append(_catalog_row_from_meta(meta, source_url=raw))
        except (AppError, DouyinSourceError) as exc:
            errors.append(f"{raw}: {exc}")

    if not merged and errors:
        state = load_feed_state()
        progress = progress_for_channel(state, channel)
        if progress.catalog:
            progress.last_error = errors[0]
            save_feed_state(state)
            logger.warning(
                "Catalog refresh failed for %s; keeping %d cached videos: %s",
                channel.label,
                len(progress.catalog),
                errors[0],
            )
            return state
        raise DouyinSourceError(errors[0])

    state = load_feed_state()
    progress = progress_for_channel(state, channel)
    progress.catalog = merged
    progress.cursor = 0
    progress.last_error = errors[0] if errors else None
    state.last_error = None
    save_feed_state(state)
    return state


def refresh_catalog(cfg: FeedConfig, channel_url: str | None = None) -> FeedState:
    """Rebuild one channel's catalog. ``channel_url`` may be any of its source links."""
    raw = (channel_url or cfg.channel_url or "").strip()
    channel = cfg.channel_by_url(raw) if raw else (cfg.channels[0] if cfg.channels else None)
    if channel is None:
        raise DouyinSourceError("Chưa cấu hình link kênh Douyin.")
    return refresh_catalog_for_channel(cfg, channel)


def refresh_all_catalogs(cfg: FeedConfig) -> FeedState:
    """Refresh every configured channel; one bad channel must not hide the rest."""
    if not cfg.channels:
        raise DouyinSourceError("Chưa cấu hình link kênh Douyin.")
    state = load_feed_state()
    for channel in cfg.channels:
        try:
            state = refresh_catalog_for_channel(cfg, channel)
        except (AppError, DouyinSourceError) as exc:
            state = load_feed_state()
            progress_for_channel(state, channel).last_error = str(exc)
            save_feed_state(state)
            logger.error("Catalog refresh failed for %s: %s", channel.label, exc)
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
    *,
    channel: ChannelConfig | None = None,
) -> list[DouyinVideoMeta]:
    """Pick up to the channel's daily limit of videos, from cursor upward."""
    if channel is None and isinstance(channel_url, ChannelConfig):
        channel = channel_url
        channel_url = None
    if channel is None:
        raw = (channel_url or cfg.channel_url or "").strip()
        channel = cfg.channel_by_url(raw) if raw else (cfg.channels[0] if cfg.channels else None)
    if channel is None:
        return []

    progress = progress_for_channel(state, channel)
    daily_limit = limit or channel.daily_limit or config.FEED_DAILY_LIMIT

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
        progress = progress_for_channel(state, channel)
        rows = _catalog_rows(progress)
        channels.append(
            {
                **asdict(channel),
                "id": channel.channel_id,
                "label": channel.label,
                "watermark": channel.watermark,
                "avatar": channel.avatar,
                "avatar_url": f"/api/channels/{channel.channel_id}/avatar" if channel.avatar_path else None,
                "urls": list(channel.urls),
                "source_count": len(channel.urls),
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
        "busy_channel": feed_busy_detail(),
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


def _record_channel_result(channel_id: str, video_id: str, *, ok: bool) -> None:
    """Persist one clip's outcome immediately, so a crash cannot lose it."""
    if not video_id or not channel_id:
        return
    with _state_lock:
        state = load_feed_state()
        state.progress_for_channel(channel_id).record_result(video_id, ok=ok)
        save_feed_state(state)


def _process_feed_item(
    channel: ChannelConfig,
    meta: DouyinVideoMeta,
    *,
    dub: bool,
    keep_music: bool,
    replace_audio: bool,
    duck_original: bool,
    gemini: bool,
    artifacts: dict[str, str],
) -> tuple[str | None, str | None]:
    """Acquire and produce one clip. Returns ``(job_id, error_message)``."""
    cid = channel.channel_id
    vid = str(meta.video_id or "")
    try:
        # Forced: a retry means the media was already downloaded on the failed
        # run, and dedupe would otherwise refuse it.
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
                "feed_channel_url": channel.url,
                "feed_channel_urls": json.dumps(channel.urls, ensure_ascii=False),
                "feed_channel_id": cid,
                "feed_channel_name": channel.label,
                "channel_name": channel.label,
                "channel_avatar": str(channel.avatar_path) if channel.avatar_path else "",
                "watermark": channel.watermark,
                "watermark_pos": getattr(channel, "watermark_pos", "top_center") or "top_center",
                "tts_voice": getattr(channel, "voice", "vi-VN-NamMinhNeural") or "vi-VN-NamMinhNeural",
                "tts_voice_style": getattr(channel, "voice_style", "default") or "default",
                "subtitle_preset": getattr(channel, "subtitle_preset", "classic_white") or "classic_white",
                "gemini_api_key": getattr(channel, "gemini_api_key", "") or "",
                "douyin_video_id": str(meta.video_id or ""),
                "douyin_url": str(meta.webpage_url or ""),
                "douyin_title": str(meta.title or "")[:200],
                "source_kind": "douyin",
            },
        )
        _record_channel_result(cid, vid, ok=True)
        logger.info(
            "Feed completed job %s for %s (%s)", result.job_id, meta.video_id, channel.label
        )
        return result.job_id, None
    except (AppError, DouyinSourceError) as exc:
        msg = str(exc)
        _record_channel_result(cid, vid, ok=False)
        logger.error("Feed item failed %s: %s", meta.video_id, msg)
        return None, msg
    except Exception as exc:  # noqa: BLE001
        msg = str(exc)
        _record_channel_result(cid, vid, ok=False)
        logger.exception("Feed item crashed %s", meta.video_id)
        return None, msg


def _feed_concurrency() -> int:
    return max(1, int(getattr(config, "FEED_CONCURRENCY", 1)))


def _run_channel_items(
    channel: ChannelConfig,
    metas: list[DouyinVideoMeta],
    **kwargs: Any,
) -> list[tuple[str | None, str | None]]:
    """
    Produce a channel's clips, optionally several at a time.

    Results come back in catalog order regardless of which clip finished first,
    so the job list and the error list stay readable.
    """
    if not metas:
        return []

    workers = min(_feed_concurrency(), len(metas))
    if workers <= 1:
        return [_process_feed_item(channel, meta, **kwargs) for meta in metas]

    logger.info("Feed running %s clips concurrently for %s", workers, channel.label)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [
            pool.submit(_process_feed_item, channel, meta, **kwargs) for meta in metas
        ]
        return [future.result() for future in futures]


def _metas_for_channel(cfg: FeedConfig, channel: ChannelConfig) -> list[DouyinVideoMeta]:
    """Videos due for one channel, refreshing its catalog when exhausted."""
    state = load_feed_state()
    if not progress_for_channel(state, channel).catalog:
        state = refresh_catalog_for_channel(cfg, channel)

    metas = pick_next_metas(cfg, state, channel=channel)
    if metas:
        return metas

    state = refresh_catalog_for_channel(cfg, channel)
    return pick_next_metas(cfg, state, channel=channel)


def run_channel_feed(
    *, force: bool = False, only_channel_id: str = ""
) -> dict[str, Any]:
    """
    Download + pipeline each channel's daily quota sequentially (bottom-up).

    ``only_channel_id`` runs a single channel, which is what the per-channel
    page uses. Returns a summary dict; never raises for one bad channel.

    A feed run is unattended, so Windows sees an idle machine and drops into
    Modern Standby in the middle of a stage. That silently froze the
    2026-08-30 batch for 397 of its 426 minutes, so the whole run is held
    inside a keep-awake request.
    """
    with KeepAwake():
        return _run_channel_feed(force=force, only_channel_id=only_channel_id)


def feed_busy_detail() -> str:
    """Human label for the channel(s) currently holding the feed lock."""
    return _feed_busy_detail


def _run_channel_feed(
    *, force: bool = False, only_channel_id: str = ""
) -> dict[str, Any]:
    global _feed_busy_detail
    if not _feed_lock.acquire(blocking=False):
        msg = "Feed đang chạy."
        if _feed_busy_detail:
            msg = f"Feed đang chạy ({_feed_busy_detail}). Chờ xong hoặc restart Web UI."
        return {"status": "busy", "message": msg, "busy_channel": _feed_busy_detail}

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
        wanted = (only_channel_id or "").strip()
        targets = [c for c in cfg.channels if c.enabled]
        if wanted:
            targets = [c for c in targets if c.channel_id == wanted]
            if not targets:
                logger.warning("Feed run: channel id %r not found", wanted)
                return {"status": "error", "message": "Không tìm thấy kênh."}

        if not force:
            targets = [
                c for c in targets if state.last_run_dates.get(c.channel_id) != today
            ]
            if not targets:
                if wanted:
                    return {
                        "status": "skipped",
                        "message": "Kênh này hôm nay đã chạy. Bấm lại với force nếu muốn chạy thêm.",
                        "last_run_job_ids": state.last_run_job_ids,
                    }
                return {
                    "status": "skipped",
                    "message": "Tất cả kênh bật hôm nay đã chạy.",
                    "last_run_job_ids": state.last_run_job_ids,
                }

        labels = [c.label for c in targets]
        _feed_busy_detail = labels[0] if len(labels) == 1 else ", ".join(labels)
        logger.info(
            "Feed run start: %s (only=%s force=%s)",
            _feed_busy_detail,
            wanted or "*",
            force,
        )

        gemini_key_ok = bool((config.GEMINI_API_KEY or "").strip())
        per_channel: list[dict[str, Any]] = []

        for channel in targets:
            dub, replace_audio, duck_original, keep_music = _audio_flags(channel.audio_mode)
            artifacts = _preset_artifacts(channel.quality_preset)
            gemini = channel.gemini_polish and gemini_key_ok
            channel_jobs: list[str] = []
            channel_errors: list[str] = []
            try:
                metas = _metas_for_channel(cfg, channel)
            except (AppError, DouyinSourceError) as exc:
                msg = str(exc)
                errors.append(f"{channel.label}: {msg}")
                state = load_feed_state()
                progress_for_channel(state, channel).last_error = msg
                save_feed_state(state)
                per_channel.append(
                    {
                        "url": channel.url,
                        "urls": channel.urls,
                        "id": channel.channel_id,
                        "label": channel.label,
                        "processed": 0,
                        "errors": [msg],
                    }
                )
                logger.error("Feed channel failed %s: %s", channel.label, msg)
                continue

            outcomes = _run_channel_items(
                channel,
                metas,
                dub=dub,
                keep_music=keep_music,
                replace_audio=replace_audio,
                duck_original=duck_original,
                gemini=gemini,
                artifacts=artifacts,
            )
            for job_id, msg in outcomes:
                if job_id:
                    channel_jobs.append(job_id)
                    job_ids.append(job_id)
                elif msg:
                    channel_errors.append(msg)
                    errors.append(f"{channel.label}: {msg}")

            per_channel.append(
                {
                    "url": channel.url,
                    "urls": channel.urls,
                    "id": channel.channel_id,
                    "label": channel.label,
                    "processed": len(channel_jobs),
                    "job_ids": channel_jobs,
                    "errors": channel_errors,
                }
            )

        state = load_feed_state()
        for row in per_channel:
            if int(row.get("processed") or 0) > 0:
                state.last_run_dates[str(row["id"])] = today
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
            "ran_channels": [row["label"] for row in per_channel],
        }
    finally:
        _feed_busy_detail = ""
        _feed_lock.release()


def run_channel_feed_if_needed() -> dict[str, Any] | None:
    """Run at most one enabled channel that has not run today yet."""
    cfg = load_feed_config()
    if not cfg.enabled or not cfg.channels:
        return None
    state = load_feed_state()
    today = _today_key()
    for channel in cfg.channels:
        if not channel.enabled:
            continue
        if state.last_run_dates.get(channel.channel_id) == today:
            continue
        return run_channel_feed(force=False, only_channel_id=channel.channel_id)
    return None
