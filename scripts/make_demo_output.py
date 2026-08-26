"""One-shot demo: create sample video + burn Vietnamese ASS into output/demo_vi.mp4."""

from __future__ import annotations

import subprocess

import config
from core.ffmpeg_utils import require_ffmpeg
from core.renderer import render_subtitle
from core.subtitle import write_ass
from core.transcriber import TranscriptSegment


def main() -> None:
    config.ensure_directories()
    ffmpeg = require_ffmpeg()
    sample = config.INPUT_DIR / "demo_source.mp4"
    ass = config.TEMP_DIR / "demo.ass"
    out = config.OUTPUT_DIR / "demo_vi.mp4"
    for path in (sample, ass, out):
        if path.exists():
            path.unlink()

    cmd = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=3",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=640x360:d=3",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        "-shortest",
        "-y",
        str(sample),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise SystemExit(f"create video failed: {result.stderr}")

    segments = [
        TranscriptSegment(0.0, 1.5, "你好", translation="Xin chao"),
        TranscriptSegment(
            1.5,
            3.0,
            "世界",
            translation="The gioi — demo phu de Tieng Viet",
        ),
    ]
    write_ass(segments, ass)
    rendered = render_subtitle(sample, ass, out)
    print(f"OUTPUT: {rendered}")
    print(f"SIZE: {rendered.stat().st_size}")


if __name__ == "__main__":
    main()
