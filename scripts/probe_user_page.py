"""Diagnose Douyin channel listing: run the browser strategy against one URL."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

from core.douyin_source.strategies.browser import list_channel_videos  # noqa: E402

url = sys.argv[1] if len(sys.argv) > 1 else ""
limit = int(sys.argv[2]) if len(sys.argv) > 2 else 20

metas = list_channel_videos(url, limit=limit, on_progress=lambda m: print(" ", m))
print(f"found {len(metas)} videos")
for meta in metas[:10]:
    print(f"  {meta.video_id}  {meta.duration_s}s  {(meta.title or '')[:60]}")
