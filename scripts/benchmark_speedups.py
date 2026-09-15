"""
Measure the three scaling changes on this machine: encoder, TTS, clip parallelism.

Every part writes only into ``temp/``; nothing in ``output/`` is touched.

Usage:
    python scripts/benchmark_speedups.py encoder <clip.mp4>
    python scripts/benchmark_speedups.py tts [sentences]
    python scripts/benchmark_speedups.py pipeline <clip1.mp4> <clip2.mp4>
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
from core.encoder_probe import encoder_quality_args, list_encoders  # noqa: E402
from core.ffmpeg_utils import get_media_duration, require_ffmpeg  # noqa: E402
from core.renderer import build_video_filters  # noqa: E402
from core.subtitle import write_ass  # noqa: E402
from core.transcriber import TranscriptSegment  # noqa: E402

BENCH_DIR = config.TEMP_DIR / "_bench"


def _utf8_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _bench_subs(duration: float) -> Path:
    """A few Vietnamese cues, so the ASS burn costs what it costs in production."""
    BENCH_DIR.mkdir(parents=True, exist_ok=True)
    path = BENCH_DIR / "bench.ass"
    if path.exists():
        path.unlink()
    step = max(1.0, duration / 6)
    segments = [
        TranscriptSegment(
            start=i * step,
            end=min(duration, i * step + step * 0.8),
            text="测试",
            translation=f"Dòng phụ đề tiếng Việt số {i + 1} để đo tốc độ",
        )
        for i in range(6)
        if i * step < duration
    ]
    write_ass(segments, path)
    return path


def bench_encoder(clip: Path) -> None:
    """Render the same clip with each usable encoder and compare time and size."""
    ffmpeg = require_ffmpeg()
    duration = get_media_duration(clip) or 0.0
    subs = _bench_subs(duration)
    mode, graph = build_video_filters(subs, cover_old_subs=True, video_size=(1080, 1920))
    available = list_encoders()
    candidates = ["libx264"] + [
        name for name in ("h264_nvenc", "h264_qsv", "h264_amf") if name in available
    ]

    print(f"\nClip: {clip.name} — {duration:.1f}s")
    print(f"{'encoder':<14}{'giây':>9}{'MB':>9}{'x realtime':>13}")
    for encoder in candidates:
        out = BENCH_DIR / f"enc_{encoder}.mp4"
        if out.exists():
            out.unlink()
        cmd = [
            ffmpeg, "-hide_banner", "-loglevel", "error",
            "-i", str(clip.resolve()),
            mode, graph,
        ]
        if mode == "-filter_complex":
            cmd += ["-map", "[vout]"]
        cmd += [
            "-c:v", encoder,
            *encoder_quality_args(encoder, int(config.OUTPUT_CRF)),
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            "-map", "0:a?", "-c:a", "copy",
            "-y", str(out.resolve()),
        ]
        start = time.monotonic()
        proc = subprocess.run(cmd, capture_output=True, text=True, shell=False)
        elapsed = time.monotonic() - start
        if proc.returncode != 0 or not out.is_file():
            print(f"{encoder:<14}{'lỗi':>9}  {(proc.stderr or '').strip()[-90:]}")
            continue
        size_mb = out.stat().st_size / 1_000_000
        print(f"{encoder:<14}{elapsed:>9.1f}{size_mb:>9.1f}{duration / max(elapsed, 0.01):>13.2f}")


def bench_tts(count: int) -> None:
    """Time one real Edge TTS batch at each concurrency level."""
    from core.tts import _synthesize_edge_batch

    sentences = [
        f"Đây là câu thử số {i + 1}, dùng để đo tốc độ tổng hợp giọng nói tiếng Việt."
        for i in range(count)
    ]
    print(f"\n{count} câu Edge TTS")
    print(f"{'song song':<12}{'giây':>9}{'giây/câu':>12}")
    for level in (1, 2, 4, 6):
        work = BENCH_DIR / f"tts_{level}"
        if work.exists():
            shutil.rmtree(work)
        work.mkdir(parents=True, exist_ok=True)
        config.TTS_EDGE_CONCURRENCY = level
        items = [(text, work / f"u{i:03d}.wav") for i, text in enumerate(sentences)]
        start = time.monotonic()
        _synthesize_edge_batch(items)
        elapsed = time.monotonic() - start
        print(f"{level:<12}{elapsed:>9.1f}{elapsed / count:>12.2f}")


def bench_pipeline(clips: list[Path]) -> None:
    """One clip alone versus the same clips produced at the same time."""
    from core import pipeline

    def run(clip: Path, tag: str) -> float:
        start = time.monotonic()
        # Never let a benchmark touch output/: those MP4s are the user's.
        pipeline.run_pipeline(
            clip,
            dub=True,
            keep_music=False,
            duck_original=True,
            model="medium",
            output_path=BENCH_DIR / f"bench_{tag}_{clip.stem}.mp4",
            job_id=pipeline.make_job_id(f"bench_{tag}"),
            pause_for_review=False,
            gemini_polish=False,
            artifacts={"whisper_beam": "5", "quality_preset": "quality"},
        )
        return time.monotonic() - start

    solo = run(clips[0], "solo")
    print(f"\n1 clip tuần tự: {solo:.1f}s")

    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=len(clips)) as pool:
        futures = [
            pool.submit(run, clip, f"par{i}") for i, clip in enumerate(clips)
        ]
        spans = [f.result() for f in futures]
    together = time.monotonic() - start
    print(f"{len(clips)} clip song song: {together:.1f}s (mỗi clip {', '.join(f'{s:.1f}' for s in spans)})")
    print(f"Tuần tự tương đương sẽ là khoảng {solo * len(clips):.1f}s")


def main() -> int:
    _utf8_console()
    BENCH_DIR.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    what = sys.argv[1]
    if what == "encoder":
        bench_encoder(Path(sys.argv[2]))
    elif what == "tts":
        bench_tts(int(sys.argv[2]) if len(sys.argv) > 2 else 10)
    elif what == "pipeline":
        bench_pipeline([Path(p) for p in sys.argv[2:]])
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
