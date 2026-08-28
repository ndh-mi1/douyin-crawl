"""
Time one full Douyin → Vietnamese MP4 run, stage by stage.

Answers the only question that matters for scaling: how many minutes of machine
time does one clip cost, and which stage owns them.

Usage:
    python scripts/benchmark_clip.py <douyin-url> [--preset quality|standard|fast]
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
from core import pipeline  # noqa: E402
from core.douyin_source.service import ingest_douyin_url  # noqa: E402
from core.ffmpeg_utils import get_media_duration  # noqa: E402

logger = logging.getLogger("benchmark")

PRESETS = {
    "fast": {"model": "small", "beam": "1", "gemini": False},
    "standard": {"model": "small", "beam": "3", "gemini": False},
    "quality": {"model": "medium", "beam": "5", "gemini": True},
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("url")
    parser.add_argument("--preset", default="quality", choices=sorted(PRESETS))
    args = parser.parse_args()

    # The Windows console defaults to cp1252 and would kill the report on "đ".
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    preset = PRESETS[args.preset]

    marks: list[tuple[str, float]] = []
    t0 = time.monotonic()

    def mark(label: str) -> None:
        marks.append((label, time.monotonic() - t0))

    results = ingest_douyin_url(args.url, limit=1, force=True)
    if not results:
        print("Không tải được video nào từ link này.")
        return 1
    video = Path(results[0].local_path)
    mark("tải video")

    duration = get_media_duration(video) or 0.0
    print(f"\nClip: {video.name} — {duration:.1f}s\n")

    last_stage = {"name": None}

    def on_progress(stage: str) -> None:
        if stage != last_stage["name"]:
            if last_stage["name"]:
                mark(last_stage["name"])
            last_stage["name"] = stage

    result = pipeline.run_pipeline(
        video,
        dub=True,
        keep_music=False,
        duck_original=True,
        model=preset["model"],
        pause_for_review=False,
        gemini_polish=preset["gemini"],
        progress=on_progress,
    )
    if last_stage["name"]:
        mark(last_stage["name"])
    total = time.monotonic() - t0

    print(f"\n=== BENCHMARK preset={args.preset} model={preset['model']} ===")
    print(f"{'giai đoạn':<28}{'giây':>9}{'% tổng':>9}")
    previous = 0.0
    for label, at in marks:
        span = at - previous
        previous = at
        print(f"{label:<28}{span:>9.1f}{span / total * 100:>8.0f}%")
    print(f"{'TỔNG':<28}{total:>9.1f}{100:>8.0f}%")
    print(f"\nTỉ lệ so với thời lượng clip: {total / max(duration, 1):.2f}x realtime")
    print(f"Ước tính 90 clip/ngày: {total * 90 / 3600:.1f} giờ máy chạy")
    print(f"Output: {result.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
