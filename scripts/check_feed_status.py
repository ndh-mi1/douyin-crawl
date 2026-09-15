"""Quick snapshot: which channel is running and whether jobs look stuck."""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from core.pipeline import read_status  # noqa: E402


def _channel_names() -> dict[str, str]:
    cfg_path = Path(config.FEED_CONFIG_FILE)
    if not cfg_path.is_file():
        return {}
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    out: dict[str, str] = {}
    for ch in cfg.get("channels", []):
        url = (ch.get("url") or "").split("\n")[0].strip()
        if not url and ch.get("urls"):
            url = ch["urls"][0]
        m = re.search(r"/user/([^/?#]+)", url)
        raw = m.group(1) if m else url
        out[raw[:26]] = ch.get("name") or raw[:26]
    return out


def main() -> int:
    now = datetime.now(timezone.utc)
    names = _channel_names()
    jobs_dir = Path(config.JOBS_DIR)

    running: list[dict] = []
    stale: list[dict] = []
    recent_done: list[dict] = []

    if jobs_dir.is_dir():
        for job_dir in sorted(jobs_dir.iterdir()):
            status_path = job_dir / "status.json"
            if not job_dir.is_dir() or not status_path.is_file():
                continue
            try:
                status = read_status(status_path)
            except Exception as exc:  # noqa: BLE001
                stale.append({"job": job_dir.name, "error": f"bad status: {exc}"})
                continue

            arts = status.artifacts or {}
            ch_id = str(arts.get("feed_channel_id") or "")
            ch_name = str(arts.get("feed_channel_name") or names.get(ch_id, ch_id or "—"))
            updated = status.updated_at or status.created_at or ""
            age_min = None
            if updated:
                try:
                    ts = datetime.fromisoformat(updated.replace("Z", "+00:00"))
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                    age_min = (now - ts).total_seconds() / 60
                except ValueError:
                    pass

            row = {
                "job": status.job_id,
                "status": status.status,
                "stage": status.stage,
                "progress": status.progress,
                "channel": ch_name,
                "video": arts.get("douyin_video_id"),
                "age_min": round(age_min, 1) if age_min is not None else None,
                "error": status.error,
            }
            if status.status in {"running", "pending", "waiting_review"}:
                if age_min is not None and age_min > 30:
                    stale.append(row)
                else:
                    running.append(row)
            elif status.status == "done" and age_min is not None and age_min < 180:
                recent_done.append(row)

    try:
        from core.channel_feed import feed_status_dict

        feed = feed_status_dict()
    except Exception as exc:  # noqa: BLE001
        feed = {"error": str(exc)}

    print("=== FEED LOCK ===")
    print("busy:", feed.get("busy"))
    print("busy_channel:", feed.get("busy_channel"))

    print("\n=== RUNNING / PENDING ===")
    if running:
        for r in running:
            print(r)
    else:
        print("(không có)")

    print("\n=== CÓ THỂ TREO (>30 phút không cập nhật) ===")
    if stale:
        for r in stale:
            print(r)
    else:
        print("(không có)")

    print("\n=== VỪA XONG (3 giờ gần đây) ===")
    for r in recent_done[:10]:
        print(r)
    if not recent_done:
        print("(không có)")

    print("\n=== KÊNH (hàng đợi) ===")
    for ch in feed.get("channels") or []:
        att = []
        state_ch = (feed.get("state") or {})
        print(
            f"  {ch.get('label')}: remaining={ch.get('remaining')}, "
            f"failed={ch.get('failed_count')}, last_error={ch.get('last_error')}"
        )

    state_path = Path(config.FEED_STATE_FILE)
    if state_path.is_file():
        raw = json.loads(state_path.read_text(encoding="utf-8"))
        print("\n=== FEED STATE FILE ===")
        print("updated_at:", raw.get("updated_at"))
        print("last_run_dates:", raw.get("last_run_dates"))
        for key, prog in (raw.get("channels") or {}).items():
            label = names.get(str(key)[:26], str(key)[:30])
            attempts = prog.get("attempts") or {}
            if attempts:
                print(f"  {label}: attempts={attempts}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
