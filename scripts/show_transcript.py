"""Print a job transcript as start/end + Chinese + Vietnamese, for eyeballing sync and repeats."""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

    if len(sys.argv) < 2:
        print("usage: python scripts/show_transcript.py <transcript.json>")
        return 2

    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    segments = data if isinstance(data, list) else data.get("segments", [])
    for seg in segments:
        zh = (seg.get("text") or "").strip()
        vi = (seg.get("translation") or "").strip()
        print(f"{seg['start']:6.1f}-{seg['end']:6.1f}  {zh[:34]:<36} | {vi[:56]}")
    print(f"\n{len(segments)} câu")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
