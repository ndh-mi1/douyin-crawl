"""Tests for daily channel feed state."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.channel_feed import (
    FeedConfig,
    FeedState,
    load_feed_config,
    load_feed_state,
    pick_next_metas,
    save_feed_config,
    save_feed_state,
)
from core.douyin_source.state import mark_ingested


def test_feed_config_roundtrip(tmp_path: Path, monkeypatch) -> None:
    cfg_path = tmp_path / "feed_config.json"
    monkeypatch.setattr("core.channel_feed._config_path", lambda: cfg_path)
    cfg = FeedConfig(channel_url="https://www.douyin.com/user/MS4w", daily_limit=3)
    save_feed_config(cfg)
    loaded = load_feed_config()
    assert loaded.channel_url == cfg.channel_url
    assert loaded.daily_limit == 3


def test_pick_next_metas_bottom_up_cursor(tmp_path: Path, monkeypatch) -> None:
    state_path = tmp_path / "douyin_state.json"
    state_file = tmp_path / "feed_state.json"
    monkeypatch.setattr("core.channel_feed._state_path", lambda: state_file)
    monkeypatch.setattr("core.douyin_source.state.default_state_path", lambda: state_path)

    state = FeedState(
        catalog=[
            {"video_id": "111", "webpage_url": "https://x/111", "title": "A"},
            {"video_id": "222", "webpage_url": "https://x/222", "title": "B"},
            {"video_id": "333", "webpage_url": "https://x/333", "title": "C"},
        ],
        cursor=0,
    )
    save_feed_state(state)
    cfg = FeedConfig(daily_limit=2)

    picked = pick_next_metas(cfg, load_feed_state())
    assert [m.video_id for m in picked] == ["111", "222"]

    mark_ingested("111", path=state_path)
    state = load_feed_state()
    picked2 = pick_next_metas(cfg, state)
    assert [m.video_id for m in picked2] == ["333"]
    assert load_feed_state().cursor == 3
