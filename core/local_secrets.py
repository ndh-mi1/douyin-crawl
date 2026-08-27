"""Persist local secrets (gitignored temp file)."""

from __future__ import annotations

import os
from pathlib import Path

import config


def secrets_file() -> Path:
    return config.LOCAL_SECRETS_FILE


def gemini_configured() -> bool:
    return bool((os.getenv("GEMINI_API_KEY") or config.GEMINI_API_KEY or "").strip())


def save_gemini_api_key(key: str) -> Path:
    """Write GEMINI_API_KEY to local_secrets.env and update process env."""
    cleaned = (key or "").strip()
    if not cleaned:
        raise ValueError("API key trống")
    path = secrets_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = [
        "# Local secrets — DO NOT COMMIT (temp/** is gitignored)",
        "# Reload: restart Web UI sau khi sửa tay",
        "",
    ]
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("GEMINI_API_KEY="):
                continue
            if line.strip().startswith("# Local secrets"):
                continue
            lines.append(line)
    lines.append(f"GEMINI_API_KEY={cleaned}")
    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    os.environ["GEMINI_API_KEY"] = cleaned
    # Refresh config module binding for same process
    import config as cfg_mod

    cfg_mod.GEMINI_API_KEY = cleaned
    return path.resolve()
