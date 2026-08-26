"""Re-burn download.mp4 with larger VI subs + cover bar (reuse transcript)."""

from __future__ import annotations

import config
from core.renderer import render_subtitle
from core.subtitle import generate_subtitles
from core.transcriber import segments_from_json


def main() -> None:
    config.ensure_directories()
    stem = "download"
    transcript = config.TEMP_DIR / f"{stem}_transcript.json"
    if not transcript.is_file():
        raise SystemExit(f"Missing transcript: {transcript} — run full pipeline first")

    segments = segments_from_json(transcript)
    ass_path = config.TEMP_DIR / f"{stem}.ass"
    srt_path = config.TEMP_DIR / f"{stem}.srt"
    for path in (ass_path, srt_path):
        if path.exists():
            path.unlink()

    ass_file, _srt = generate_subtitles(segments, ass_path, srt_path)
    video = config.INPUT_DIR / f"{stem}.mp4"
    out = config.OUTPUT_DIR / f"{stem}_vi.mp4"
    # If the previous output is open in a player, write a new name.
    try:
        if out.exists():
            out.unlink()
    except OSError:
        out = config.OUTPUT_DIR / f"{stem}_vi_blur.mp4"
        if out.exists():
            try:
                out.unlink()
            except OSError as exc:
                raise SystemExit(f"Cannot overwrite output (close the player): {exc}") from exc

    rendered = render_subtitle(video, ass_file, out)
    print(f"OUTPUT: {rendered}")
    print(f"SIZE: {rendered.stat().st_size}")
    print(
        f"font_size={config.SUBTITLE_FONT_SIZE} "
        f"cover={config.COVER_OLD_SUBS} "
        f"bar_h={config.COVER_BAR_HEIGHT_RATIO} "
        f"blur={config.COVER_BAR_BLUR_RADIUS}:{config.COVER_BAR_BLUR_POWER}"
    )


if __name__ == "__main__":
    main()
