"""Run one channel's queue end-to-end from the console, with a live log.

Useful when the Web UI is down or when you want more clips than the channel's
daily limit in a single pass.

    python scripts/run_channel_batch.py "Kiến Thức" --count 6
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from core.channel_feed import (  # noqa: E402
    load_feed_config,
    run_channel_feed,
    save_feed_config,
)

def _utf8_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass


def main() -> int:
    _utf8_console()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("channel", help="Part of the channel name or its id")
    parser.add_argument("--count", type=int, default=0, help="Clips this run")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    cfg = load_feed_config()
    needle = args.channel.strip().lower()
    matches = [
        c
        for c in cfg.channels
        if needle in c.label.lower() or needle == c.channel_id.lower()
    ]
    if len(matches) != 1:
        names = ", ".join(c.label for c in cfg.channels) or "(chưa có kênh nào)"
        print(f"Không xác định được kênh từ {args.channel!r}. Có: {names}")
        return 2

    channel = matches[0]
    restore_to = channel.daily_limit
    if args.count and args.count != restore_to:
        channel.daily_limit = max(1, min(20, args.count))
        save_feed_config(cfg)

    print(f"Kênh: {channel.label}  |  tag: {channel.watermark}")
    print(f"Chạy {channel.daily_limit} clip, preset {channel.quality_preset}\n")

    started = time.time()
    try:
        summary = run_channel_feed(force=True, only_channel_id=channel.channel_id)
    finally:
        if channel.daily_limit != restore_to:
            fresh = load_feed_config()
            target = fresh.channel_by_id(channel.channel_id)
            if target is not None:
                target.daily_limit = restore_to
                save_feed_config(fresh)

    mins = (time.time() - started) / 60
    print(f"\n=== Xong sau {mins:.1f} phút ===")
    print(f"status: {summary.get('status')}")
    for job_id in summary.get("jobs", []):
        print(f"  job {job_id}")
    for err in summary.get("errors", []):
        print(f"  LỖI {err}")

    made = sorted(config.OUTPUT_DIR.glob("*_vi.mp4"), key=lambda p: p.stat().st_mtime)
    for path in made[-args.count or -3:]:
        size = path.stat().st_size / 1_048_576
        print(f"  MP4 {path.name}  {size:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
