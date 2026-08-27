"""Persistent ingest state (dedupe by video id)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import config


def default_state_path() -> Path:
    return config.TEMP_DIR / "douyin_state.json"


def load_state(path: Path | None = None) -> dict:
    source = Path(path) if path else default_state_path()
    if not source.is_file():
        return {"ingested_ids": {}, "updated_at": None}
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"ingested_ids": {}, "updated_at": None}
    if not isinstance(raw, dict):
        return {"ingested_ids": {}, "updated_at": None}
    ids = raw.get("ingested_ids") or {}
    if not isinstance(ids, dict):
        ids = {}
    return {"ingested_ids": dict(ids), "updated_at": raw.get("updated_at")}


def save_state(state: dict, path: Path | None = None) -> Path:
    destination = Path(path) if path else default_state_path()
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "ingested_ids": dict(state.get("ingested_ids") or {}),
        "updated_at": datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat(),
    }
    destination.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return destination.resolve()


def mark_ingested(video_id: str, *, path: Path | None = None) -> None:
    state = load_state(path)
    state.setdefault("ingested_ids", {})[str(video_id)] = (
        datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    )
    save_state(state, path)


def was_ingested(video_id: str, *, path: Path | None = None) -> bool:
    state = load_state(path)
    return str(video_id) in (state.get("ingested_ids") or {})
