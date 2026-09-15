"""Tests for daily channel feed state."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

import config
from core.errors import DouyinSourceError, PipelineError

from core.channel_feed import (
    ChannelConfig,
    ChannelProgress,
    FeedConfig,
    FeedState,
    load_feed_config,
    load_feed_state,
    migrate_feed_state,
    pick_next_metas,
    progress_for_channel,
    refresh_catalog_for_channel,
    save_feed_config,
    save_feed_state,
)
from core.douyin_source.types import DouyinVideoMeta
from core.douyin_source.state import mark_ingested

CHANNEL_A = "https://www.douyin.com/user/AAA"
CHANNEL_B = "https://www.douyin.com/user/BBB"


def _catalog(*ids: str) -> list[dict]:
    return [
        {"video_id": vid, "webpage_url": f"https://x/{vid}", "title": vid}
        for vid in ids
    ]


def _cfg(*urls: str, **kwargs) -> FeedConfig:
    return FeedConfig(channels=[ChannelConfig(url=u, **kwargs) for u in urls])


def test_feed_config_roundtrip(tmp_path: Path, monkeypatch) -> None:
    cfg_path = tmp_path / "feed_config.json"
    monkeypatch.setattr("core.channel_feed._config_path", lambda: cfg_path)
    save_feed_config(
        FeedConfig(
            channels=[
                ChannelConfig(url=CHANNEL_A, name="Kênh A", daily_limit=3),
                ChannelConfig(url=CHANNEL_B, daily_limit=5, quality_preset="fast"),
            ]
        )
    )

    loaded = load_feed_config()
    assert loaded.channel_urls == [CHANNEL_A, CHANNEL_B]
    assert loaded.channel_url == CHANNEL_A
    assert loaded.channels[0].name == "Kênh A"
    assert loaded.channels[0].daily_limit == 3
    assert loaded.channels[1].daily_limit == 5
    assert loaded.channels[1].quality_preset == "fast"


def test_channels_can_differ_in_settings() -> None:
    """Each channel carries its own recipe; one must not leak into another."""
    cfg = FeedConfig.from_dict(
        {
            "channels": [
                {"url": CHANNEL_A, "quality_preset": "quality", "daily_limit": 2},
                {"url": CHANNEL_B, "quality_preset": "fast", "audio_mode": "subs"},
            ]
        }
    )
    a, b = cfg.channels
    assert (a.quality_preset, a.daily_limit, a.audio_mode) == ("quality", 2, "duck")
    assert (b.quality_preset, b.audio_mode) == ("fast", "subs")


def test_old_global_settings_become_channel_defaults() -> None:
    """Upgrading a one-setting-for-all config must not change how channels run."""
    cfg = FeedConfig.from_dict(
        {
            "channel_urls": [CHANNEL_A, CHANNEL_B],
            "daily_limit": 4,
            "audio_mode": "subs",
            "quality_preset": "fast",
        }
    )
    assert all(c.daily_limit == 4 for c in cfg.channels)
    assert all(c.audio_mode == "subs" for c in cfg.channels)
    assert all(c.quality_preset == "fast" for c in cfg.channels)


def test_channel_id_is_stable_and_unique() -> None:
    cfg = _cfg(CHANNEL_A, CHANNEL_B)
    first, second = cfg.channels
    assert first.channel_id == ChannelConfig(url=CHANNEL_A).channel_id
    assert first.channel_id != second.channel_id
    assert cfg.channel_by_id(second.channel_id).url == CHANNEL_B


def test_feed_config_reads_single_channel_files(monkeypatch) -> None:
    """Configs written before multi-channel support must keep working."""
    cfg = FeedConfig.from_dict({"channel_url": CHANNEL_A, "daily_limit": 2})
    assert cfg.channel_urls == [CHANNEL_A]
    assert cfg.channel_url == CHANNEL_A


def test_feed_config_accepts_pasted_lines_and_caps_channels(monkeypatch) -> None:
    monkeypatch.setattr("config.FEED_MAX_CHANNELS", 5)
    blob = "\n".join(f"https://www.douyin.com/user/{i}" for i in range(8))
    cfg = FeedConfig.from_dict({"channel_urls": blob})
    assert len(cfg.channel_urls) == 5
    assert cfg.channel_urls[0].endswith("/0")


def test_feed_config_drops_duplicate_channels() -> None:
    cfg = FeedConfig.from_dict({"channel_urls": [CHANNEL_A, CHANNEL_A, CHANNEL_B]})
    assert cfg.channel_urls == [CHANNEL_A, CHANNEL_B]


def test_pick_next_metas_bottom_up_cursor(tmp_path: Path, monkeypatch) -> None:
    state_path = tmp_path / "douyin_state.json"
    state_file = tmp_path / "feed_state.json"
    monkeypatch.setattr("core.channel_feed._state_path", lambda: state_file)
    monkeypatch.setattr("core.douyin_source.state.default_state_path", lambda: state_path)

    save_feed_state(
        FeedState(
            channels={CHANNEL_A: ChannelProgress(catalog=_catalog("111", "222", "333"))}
        )
    )
    cfg = _cfg(CHANNEL_A, daily_limit=2)

    picked = pick_next_metas(cfg, load_feed_state(), CHANNEL_A)
    assert [m.video_id for m in picked] == ["111", "222"]

    # Nothing finished yet, so the same two are still first in line.
    assert [m.video_id for m in pick_next_metas(cfg, load_feed_state(), CHANNEL_A)] == [
        "111",
        "222",
    ]

    state = load_feed_state()
    state.progress_for(CHANNEL_A).record_result("111", ok=True)
    save_feed_state(state)
    assert [m.video_id for m in pick_next_metas(cfg, load_feed_state(), CHANNEL_A)] == [
        "222",
        "333",
    ]


def test_failed_clip_is_retried_then_given_up_on(tmp_path: Path, monkeypatch) -> None:
    """A crashed clip must come back, not vanish from the queue like it used to."""
    monkeypatch.setattr("core.channel_feed._state_path", lambda: tmp_path / "feed.json")
    monkeypatch.setattr(
        "core.douyin_source.state.default_state_path",
        lambda: tmp_path / "douyin_state.json",
    )
    monkeypatch.setattr(config, "FEED_MAX_ATTEMPTS", 2)

    save_feed_state(
        FeedState(channels={CHANNEL_A: ChannelProgress(catalog=_catalog("111", "222"))})
    )
    cfg = _cfg(CHANNEL_A, daily_limit=1)

    assert [m.video_id for m in pick_next_metas(cfg, load_feed_state(), CHANNEL_A)] == ["111"]

    state = load_feed_state()
    state.progress_for(CHANNEL_A).record_result("111", ok=False)
    save_feed_state(state)
    assert [m.video_id for m in pick_next_metas(cfg, load_feed_state(), CHANNEL_A)] == ["111"]

    state = load_feed_state()
    state.progress_for(CHANNEL_A).record_result("111", ok=False)
    save_feed_state(state)
    # Two failures is enough; the queue stops blocking on it.
    assert [m.video_id for m in pick_next_metas(cfg, load_feed_state(), CHANNEL_A)] == ["222"]


def test_waiting_count_matches_clips_without_an_mp4(tmp_path: Path, monkeypatch) -> None:
    """The «còn chờ» number counted picked clips as done even when they crashed."""
    import core.channel_feed as feed

    monkeypatch.setattr(feed, "_state_path", lambda: tmp_path / "feed_state.json")
    monkeypatch.setattr(feed, "_config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr(
        "core.douyin_source.state.default_state_path",
        lambda: tmp_path / "douyin_state.json",
    )
    save_feed_config(_cfg(CHANNEL_A, daily_limit=3))

    progress = ChannelProgress(catalog=_catalog("111", "222", "333", "444"))
    progress.record_result("111", ok=True)
    progress.record_result("222", ok=False)
    save_feed_state(FeedState(channels={CHANNEL_A: progress}))

    channel = feed.feed_status_dict()["channels"][0]
    assert channel["catalog_count"] == 4
    # One finished; the crashed one is still waiting along with the untouched two.
    assert channel["remaining"] == 3
    assert channel["failed_count"] == 0


def test_existing_mp4_counts_as_finished(tmp_path: Path, monkeypatch) -> None:
    """Older state has no bookkeeping, so the exported file is the source of truth."""
    import core.channel_feed as feed

    monkeypatch.setattr(feed, "_state_path", lambda: tmp_path / "feed_state.json")
    monkeypatch.setattr(feed, "_config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr(
        "core.douyin_source.state.default_state_path",
        lambda: tmp_path / "douyin_state.json",
    )
    out = tmp_path / "output"
    out.mkdir()
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    (out / "111_vi.mp4").write_bytes(b"MP4")

    save_feed_config(_cfg(CHANNEL_A, daily_limit=3))
    save_feed_state(
        FeedState(channels={CHANNEL_A: ChannelProgress(catalog=_catalog("111", "222"))})
    )

    assert feed.feed_status_dict()["channels"][0]["remaining"] == 1
    cfg = _cfg(CHANNEL_A, daily_limit=3)
    picked = pick_next_metas(cfg, load_feed_state(), CHANNEL_A)
    assert [m.video_id for m in picked] == ["222"]


def _feed_run_env(tmp_path: Path, monkeypatch, cfg: FeedConfig):
    """Point feed files at tmp_path and stub out download + pipeline."""
    import core.channel_feed as feed

    monkeypatch.setattr(feed, "_state_path", lambda: tmp_path / "feed_state.json")
    monkeypatch.setattr(feed, "_config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr(
        "core.douyin_source.state.default_state_path",
        lambda: tmp_path / "douyin_state.json",
    )
    monkeypatch.setattr(feed, "load_feed_config", lambda: cfg)
    monkeypatch.setattr(feed, "was_ingested", lambda vid, **kw: False)

    def fake_acquire(meta, **kwargs):
        path = tmp_path / f"{meta.video_id}.mp4"
        path.write_bytes(b"MP4")
        return SimpleNamespace(local_path=path, meta=meta)

    monkeypatch.setattr(feed, "acquire_video_meta", fake_acquire)
    return feed


def test_run_feed_processes_every_channel(tmp_path: Path, monkeypatch) -> None:
    cfg = _cfg(CHANNEL_A, CHANNEL_B, daily_limit=2, gemini_polish=False)
    feed = _feed_run_env(tmp_path, monkeypatch, cfg)

    save_feed_state(
        FeedState(
            channels={
                CHANNEL_A: ChannelProgress(catalog=_catalog("a1", "a2")),
                CHANNEL_B: ChannelProgress(catalog=_catalog("b1", "b2")),
            }
        )
    )

    seen: list[str] = []

    def fake_pipeline(video_path, **kwargs):
        seen.append(Path(video_path).stem)
        return SimpleNamespace(job_id=f"job_{Path(video_path).stem}", output=None)

    monkeypatch.setattr(feed, "run_pipeline", fake_pipeline)
    result = feed.run_channel_feed(force=True)

    assert result["status"] == "ok"
    assert seen == ["a1", "a2", "b1", "b2"]
    assert [c["processed"] for c in result["channels"]] == [2, 2]


def test_one_broken_channel_does_not_stop_the_others(tmp_path: Path, monkeypatch) -> None:
    cfg = _cfg(CHANNEL_A, CHANNEL_B, daily_limit=1, gemini_polish=False)
    feed = _feed_run_env(tmp_path, monkeypatch, cfg)

    save_feed_state(
        FeedState(
            channels={
                CHANNEL_A: ChannelProgress(catalog=_catalog("a1")),
                CHANNEL_B: ChannelProgress(catalog=_catalog("b1")),
            }
        )
    )

    seen: list[str] = []

    def fake_pipeline(video_path, **kwargs):
        stem = Path(video_path).stem
        if stem == "a1":
            raise PipelineError("ffmpeg exploded")
        seen.append(stem)
        return SimpleNamespace(job_id=f"job_{stem}", output=None)

    monkeypatch.setattr(feed, "run_pipeline", fake_pipeline)
    result = feed.run_channel_feed(force=True)

    assert seen == ["b1"], "channel B must still run after channel A failed"
    assert result["processed"] == 1
    assert any("ffmpeg exploded" in e for e in result["errors"])


def test_run_one_channel_only(tmp_path: Path, monkeypatch) -> None:
    """The per-channel page runs just that channel."""
    cfg = _cfg(CHANNEL_A, CHANNEL_B, daily_limit=1, gemini_polish=False)
    feed = _feed_run_env(tmp_path, monkeypatch, cfg)
    save_feed_state(
        FeedState(
            channels={
                CHANNEL_A: ChannelProgress(catalog=_catalog("a1")),
                CHANNEL_B: ChannelProgress(catalog=_catalog("b1")),
            }
        )
    )

    seen: list[str] = []
    monkeypatch.setattr(
        feed,
        "run_pipeline",
        lambda video_path, **kw: (
            seen.append(Path(video_path).stem),
            SimpleNamespace(job_id="job", output=None),
        )[1],
    )

    target = cfg.channels[1].channel_id
    result = feed.run_channel_feed(force=True, only_channel_id=target)

    assert seen == ["b1"]
    assert [c["id"] for c in result["channels"]] == [target]


def test_disabled_channel_is_skipped(tmp_path: Path, monkeypatch) -> None:
    cfg = FeedConfig(
        channels=[
            ChannelConfig(url=CHANNEL_A, daily_limit=1, enabled=False),
            ChannelConfig(url=CHANNEL_B, daily_limit=1),
        ]
    )
    feed = _feed_run_env(tmp_path, monkeypatch, cfg)
    save_feed_state(
        FeedState(
            channels={
                CHANNEL_A: ChannelProgress(catalog=_catalog("a1")),
                CHANNEL_B: ChannelProgress(catalog=_catalog("b1")),
            }
        )
    )

    seen: list[str] = []
    monkeypatch.setattr(
        feed,
        "run_pipeline",
        lambda video_path, **kw: (
            seen.append(Path(video_path).stem),
            SimpleNamespace(job_id="job", output=None),
        )[1],
    )
    feed.run_channel_feed(force=True)
    assert seen == ["b1"]


def test_each_channel_runs_with_its_own_settings(tmp_path: Path, monkeypatch) -> None:
    """Channel A on «Xịn» and channel B on «Nhanh» must not share a recipe."""
    cfg = FeedConfig(
        channels=[
            ChannelConfig(url=CHANNEL_A, daily_limit=1, quality_preset="quality", gemini_polish=False),
            ChannelConfig(url=CHANNEL_B, daily_limit=1, quality_preset="fast", audio_mode="subs", gemini_polish=False),
        ]
    )
    feed = _feed_run_env(tmp_path, monkeypatch, cfg)
    save_feed_state(
        FeedState(
            channels={
                CHANNEL_A: ChannelProgress(catalog=_catalog("a1")),
                CHANNEL_B: ChannelProgress(catalog=_catalog("b1")),
            }
        )
    )

    calls: list[dict] = []

    def fake_pipeline(video_path, **kwargs):
        calls.append({"stem": Path(video_path).stem, **kwargs})
        return SimpleNamespace(job_id="job", output=None)

    monkeypatch.setattr(feed, "run_pipeline", fake_pipeline)
    feed.run_channel_feed(force=True)

    a, b = calls
    assert a["model"] == "medium" and a["artifacts"]["quality_preset"] == "quality"
    assert a["dub"] is True and a["duck_original"] is True
    assert b["model"] == "small" and b["artifacts"]["quality_preset"] == "fast"
    assert b["dub"] is False, "subs-only channel must not dub"


def test_feed_run_uses_quality_preset_settings(tmp_path: Path, monkeypatch) -> None:
    """Feed output should match a manual «Xịn» run, not silently drop to defaults."""
    cfg = _cfg(
        CHANNEL_A, daily_limit=1, gemini_polish=False, quality_preset="quality"
    )
    feed = _feed_run_env(tmp_path, monkeypatch, cfg)
    save_feed_state(
        FeedState(channels={CHANNEL_A: ChannelProgress(catalog=_catalog("a1"))})
    )

    captured: dict = {}

    def fake_pipeline(video_path, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(job_id="job_a1", output=None)

    monkeypatch.setattr(feed, "run_pipeline", fake_pipeline)
    feed.run_channel_feed(force=True)

    assert captured["model"] == "medium"
    arts = captured["artifacts"]
    assert arts["quality_preset"] == "quality"
    assert arts["whisper_beam"] == str(config.WHISPER_BEAM_SIZE_QUALITY)
    assert arts["feed_channel_url"] == CHANNEL_A


def test_each_channel_keeps_its_own_cursor(tmp_path: Path, monkeypatch) -> None:
    """Advancing one channel must not skip videos in another."""
    state_path = tmp_path / "douyin_state.json"
    state_file = tmp_path / "feed_state.json"
    monkeypatch.setattr("core.channel_feed._state_path", lambda: state_file)
    monkeypatch.setattr("core.douyin_source.state.default_state_path", lambda: state_path)

    save_feed_state(
        FeedState(
            channels={
                CHANNEL_A: ChannelProgress(catalog=_catalog("a1", "a2")),
                CHANNEL_B: ChannelProgress(catalog=_catalog("b1", "b2")),
            }
        )
    )
    cfg = _cfg(CHANNEL_A, CHANNEL_B, daily_limit=1)

    assert [m.video_id for m in pick_next_metas(cfg, load_feed_state(), CHANNEL_A)] == ["a1"]
    assert [m.video_id for m in pick_next_metas(cfg, load_feed_state(), CHANNEL_B)] == ["b1"]

    state = load_feed_state()
    state.progress_for(CHANNEL_A).record_result("a1", ok=True)
    save_feed_state(state)

    state = load_feed_state()
    assert state.channels[CHANNEL_A].completed == ["a1"]
    assert state.channels[CHANNEL_B].completed == []
    assert [m.video_id for m in pick_next_metas(cfg, state, CHANNEL_A)] == ["a2"]
    # Finishing a clip in A must not move B along.
    assert [m.video_id for m in pick_next_metas(cfg, state, CHANNEL_B)] == ["b1"]


def test_one_channel_can_hold_multiple_douyin_users() -> None:
    cfg = FeedConfig.from_dict(
        {
            "channels": [
                {"name": "Gộp chủ đề", "urls": [CHANNEL_A, CHANNEL_B]},
            ]
        }
    )
    channel = cfg.channels[0]
    assert channel.urls == [CHANNEL_A, CHANNEL_B]
    assert channel.url == CHANNEL_A
    assert cfg.channel_by_url(CHANNEL_B) is channel
    assert cfg.channel_by_url(CHANNEL_A) is channel


def test_refresh_catalog_merges_all_source_users(
    tmp_path: Path, monkeypatch
) -> None:
    import core.channel_feed as feed

    monkeypatch.setattr(feed, "_config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr(feed, "_state_path", lambda: tmp_path / "feed_state.json")

    channel = ChannelConfig(name="Gộp", urls=[CHANNEL_A, CHANNEL_B])
    cfg = FeedConfig(channels=[channel])
    save_feed_config(cfg)

    def fake_discover(url: str, limit: int) -> list[DouyinVideoMeta]:
        if url.endswith("AAA"):
            return [
                DouyinVideoMeta(
                    video_id="a1",
                    webpage_url="https://x/a1",
                    title="A",
                )
            ]
        return [
            DouyinVideoMeta(
                video_id="b1",
                webpage_url="https://x/b1",
                title="B",
            )
        ]

    monkeypatch.setattr(feed, "discover_account_catalog", fake_discover)
    monkeypatch.setattr(feed, "expand_douyin_url", lambda u: u)
    monkeypatch.setattr(feed, "extract_douyin_url", lambda u: u)
    monkeypatch.setattr(feed, "reject_if_note", lambda u: None)

    feed.refresh_catalog_for_channel(cfg, channel)
    state = load_feed_state()
    progress = progress_for_channel(state, channel)
    assert [row["video_id"] for row in progress.catalog] == ["a1", "b1"]


def test_migrate_merges_legacy_url_state_into_one_channel(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr("core.channel_feed._config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr("core.channel_feed._state_path", lambda: tmp_path / "feed_state.json")

    channel = ChannelConfig(name="Gộp", urls=[CHANNEL_A, CHANNEL_B])
    cfg = FeedConfig(channels=[channel])
    save_feed_config(cfg)

    state = FeedState(
        channels={
            CHANNEL_A: ChannelProgress(catalog=_catalog("a1")),
            CHANNEL_B: ChannelProgress(catalog=_catalog("b1")),
        }
    )
    migrated = migrate_feed_state(state, cfg)
    progress = progress_for_channel(migrated, channel)
    assert [row["video_id"] for row in progress.catalog] == ["a1", "b1"]


def test_one_channel_run_does_not_block_another_channel_today(
    tmp_path: Path, monkeypatch
) -> None:
    """Channel A ran today must not skip channel B when B is run with force."""
    cfg = _cfg(CHANNEL_A, CHANNEL_B, daily_limit=1, gemini_polish=False)
    feed = _feed_run_env(tmp_path, monkeypatch, cfg)
    today = feed._today_key()
    save_feed_state(
        FeedState(
            last_run_dates={cfg.channels[0].channel_id: today},
            channels={
                cfg.channels[0].channel_id: ChannelProgress(catalog=_catalog("a1")),
                cfg.channels[1].channel_id: ChannelProgress(catalog=_catalog("b1")),
            },
        )
    )
    seen: list[str] = []

    def fake_pipeline(video_path, **kw):
        seen.append(Path(video_path).stem)
        return SimpleNamespace(job_id="job", output=None)

    monkeypatch.setattr(feed, "run_pipeline", fake_pipeline)
    target = cfg.channels[1].channel_id
    result = feed.run_channel_feed(force=True, only_channel_id=target)
    assert seen == ["b1"]
    assert result["status"] == "ok"


def test_scheduler_runs_one_channel_at_a_time(tmp_path: Path, monkeypatch) -> None:
    import core.channel_feed as feed

    monkeypatch.setattr(feed, "_config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr(feed, "_state_path", lambda: tmp_path / "feed_state.json")
    cfg = _cfg(CHANNEL_A, CHANNEL_B, daily_limit=1)
    save_feed_config(cfg)
    save_feed_state(FeedState())

    calls: list[str] = []

    def fake_run(*, force=False, only_channel_id=""):
        calls.append(only_channel_id)
        st = feed.load_feed_state()
        st.last_run_dates[only_channel_id] = feed._today_key()
        feed.save_feed_state(st)
        return {"status": "ok", "processed": 0, "channels": []}

    monkeypatch.setattr(feed, "run_channel_feed", fake_run)
    assert feed.run_channel_feed_if_needed() is not None
    assert feed.run_channel_feed_if_needed() is not None
    assert feed.run_channel_feed_if_needed() is None
    assert calls == [cfg.channels[0].channel_id, cfg.channels[1].channel_id]


def test_refresh_keeps_cached_catalog_when_discovery_fails(
    tmp_path: Path, monkeypatch
) -> None:
    import core.channel_feed as feed

    monkeypatch.setattr(feed, "_config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr(feed, "_state_path", lambda: tmp_path / "feed_state.json")

    channel = ChannelConfig(name="Giữ cache", urls=[CHANNEL_A])
    cfg = FeedConfig(channels=[channel])
    save_feed_config(cfg)
    save_feed_state(
        FeedState(
            channels={
                channel.channel_id: ChannelProgress(catalog=_catalog("keep1", "keep2"))
            }
        )
    )

    def fail_discover(url: str, limit: int):
        raise DouyinSourceError("Không đọc được video nào từ trang kênh.")

    monkeypatch.setattr(feed, "discover_account_catalog", fail_discover)
    monkeypatch.setattr(feed, "expand_douyin_url", lambda u: u)
    monkeypatch.setattr(feed, "extract_douyin_url", lambda u: u)
    monkeypatch.setattr(feed, "reject_if_note", lambda u: None)

    state = feed.refresh_catalog_for_channel(cfg, channel)
    progress = progress_for_channel(state, channel)
    assert [row["video_id"] for row in progress.catalog] == ["keep1", "keep2"]
    assert progress.last_error


def test_purge_channel_media_deletes_outputs_jobs_and_sources(
    tmp_path: Path, monkeypatch
) -> None:
    from core.channel_feed import add_channel, purge_channel_media, remove_channel
    from core.pipeline import JobStatus, write_status

    monkeypatch.setattr("core.channel_feed._config_path", lambda: tmp_path / "feed_config.json")
    monkeypatch.setattr("core.channel_feed._state_path", lambda: tmp_path / "feed_state.json")

    jobs = tmp_path / "jobs"
    out = tmp_path / "output"
    publish = out / "reels"
    douyin = tmp_path / "temp" / "douyin"
    for path in (jobs, out, publish, douyin):
        path.mkdir(parents=True)

    monkeypatch.setattr(config, "JOBS_DIR", jobs)
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(config, "PUBLISH_DIR", publish)
    monkeypatch.setattr(config, "TEMP_DIR", tmp_path / "temp")

    channel = add_channel(url=CHANNEL_A, name="Kênh A")
    cid = channel.channel_id

    mp4 = out / "vid1_vi.mp4"
    mp4.write_bytes(b"MP4")
    pub_dir = publish / "vid1_vi"
    pub_dir.mkdir()
    (pub_dir / "cover.jpg").write_bytes(b"JPG")
    src_dir = douyin / "vid1"
    src_dir.mkdir()
    (src_dir / "vid1.mp4").write_bytes(b"src")

    job_dir = jobs / "job-vid1"
    job_dir.mkdir()
    write_status(
        job_dir / "status.json",
        JobStatus(
            job_id="job-vid1",
            status="done",
            stage="done",
            progress=100.0,
            output=str(mp4),
            artifacts={
                "feed_channel_id": cid,
                "douyin_video_id": "vid1",
                "cover": str(pub_dir / "cover.jpg"),
            },
        ),
    )

    save_feed_state(
        FeedState(
            channels={
                cid: ChannelProgress(
                    catalog=_catalog("vid1", "vid2"),
                    completed=["vid1"],
                )
            }
        )
    )

    deleted = purge_channel_media(cid, channel)
    assert deleted["outputs"] == 1
    assert deleted["jobs"] == 1
    assert deleted["sources"] == 1
    assert not mp4.is_file()
    assert not pub_dir.is_dir()
    assert not src_dir.is_dir()
    assert not job_dir.is_dir()

    ok, stats = remove_channel(cid, purge_media=False)
    assert ok
    assert stats == {}
    assert load_feed_config().channels == []
