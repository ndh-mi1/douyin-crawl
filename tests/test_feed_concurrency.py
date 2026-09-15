"""Concurrent clip production inside one feed run must keep bookkeeping intact."""

from __future__ import annotations

import threading
from pathlib import Path

import config
from core.channel_feed import (
    ChannelConfig,
    _run_channel_items,
    load_feed_state,
    save_feed_state,
)
from core.channel_feed import FeedState
from core.douyin_source.types import DouyinVideoMeta

CHANNEL = "https://www.douyin.com/user/CONC"


def _metas(count: int) -> list[DouyinVideoMeta]:
    return [
        DouyinVideoMeta(video_id=f"v{i}", webpage_url=f"https://x/v{i}", title=f"t{i}")
        for i in range(count)
    ]


def _isolate_state(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr("core.channel_feed._state_path", lambda: tmp_path / "state.json")
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "output", raising=False)
    (tmp_path / "output").mkdir(exist_ok=True)
    save_feed_state(FeedState())


def test_parallel_items_record_every_result(tmp_path: Path, monkeypatch) -> None:
    """Six clips finishing at once must all land in `completed`.

    Each worker read-modify-writes the same state file, so without a lock the
    last writer would drop the other five results.
    """
    _isolate_state(tmp_path, monkeypatch)
    monkeypatch.setattr(config, "FEED_CONCURRENCY", 3, raising=False)
    barrier = threading.Barrier(3, timeout=10)
    channel = ChannelConfig(url=CHANNEL, name="Kênh")

    def fake_item(_channel, meta, **_kwargs):
        from core.channel_feed import _record_channel_result

        # Force the writes to genuinely overlap.
        try:
            barrier.wait()
        except threading.BrokenBarrierError:
            pass
        _record_channel_result(CHANNEL, str(meta.video_id), ok=True)
        return f"job_{meta.video_id}", None

    monkeypatch.setattr("core.channel_feed._process_feed_item", fake_item)
    outcomes = _run_channel_items(channel, _metas(6), dub=True)

    assert [job for job, _err in outcomes] == [f"job_v{i}" for i in range(6)]
    progress = load_feed_state().progress_for(CHANNEL)
    assert sorted(progress.completed) == [f"v{i}" for i in range(6)]


def test_parallel_items_keep_failed_attempts_separate(
    tmp_path: Path, monkeypatch
) -> None:
    _isolate_state(tmp_path, monkeypatch)
    monkeypatch.setattr(config, "FEED_CONCURRENCY", 2, raising=False)
    channel = ChannelConfig(url=CHANNEL, name="Kênh")

    def fake_item(_channel, meta, **_kwargs):
        from core.channel_feed import _record_channel_result

        vid = str(meta.video_id)
        ok = vid != "v1"
        _record_channel_result(CHANNEL, vid, ok=ok)
        return (f"job_{vid}", None) if ok else (None, "hỏng")

    monkeypatch.setattr("core.channel_feed._process_feed_item", fake_item)
    outcomes = _run_channel_items(channel, _metas(4), dub=True)

    assert outcomes[1] == (None, "hỏng")
    progress = load_feed_state().progress_for(CHANNEL)
    assert sorted(progress.completed) == ["v0", "v2", "v3"]
    assert progress.attempts["v1"] == 1


def test_results_stay_in_catalog_order_when_workers_finish_out_of_order(
    tmp_path: Path, monkeypatch
) -> None:
    _isolate_state(tmp_path, monkeypatch)
    monkeypatch.setattr(config, "FEED_CONCURRENCY", 4, raising=False)
    channel = ChannelConfig(url=CHANNEL, name="Kênh")
    import time

    def fake_item(_channel, meta, **_kwargs):
        # The first clip finishes last.
        time.sleep(0.15 if meta.video_id == "v0" else 0.01)
        return f"job_{meta.video_id}", None

    monkeypatch.setattr("core.channel_feed._process_feed_item", fake_item)
    outcomes = _run_channel_items(channel, _metas(4), dub=True)

    assert [job for job, _err in outcomes] == [f"job_v{i}" for i in range(4)]


def test_concurrency_one_runs_sequentially(tmp_path: Path, monkeypatch) -> None:
    _isolate_state(tmp_path, monkeypatch)
    monkeypatch.setattr(config, "FEED_CONCURRENCY", 1, raising=False)
    channel = ChannelConfig(url=CHANNEL, name="Kênh")
    live = 0
    peak = 0
    guard = threading.Lock()

    def fake_item(_channel, meta, **_kwargs):
        nonlocal live, peak
        with guard:
            live += 1
            peak = max(peak, live)
        with guard:
            live -= 1
        return f"job_{meta.video_id}", None

    monkeypatch.setattr("core.channel_feed._process_feed_item", fake_item)
    _run_channel_items(channel, _metas(3), dub=True)
    assert peak == 1
