"""Tests for local secrets file."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

import config
from core.local_secrets import gemini_configured, save_gemini_api_key


def test_save_gemini_api_key(tmp_path: Path, monkeypatch) -> None:
    secrets = tmp_path / "local_secrets.env"
    monkeypatch.setattr(config, "LOCAL_SECRETS_FILE", secrets)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    path = save_gemini_api_key("test-key-abc")
    assert path.is_file()
    assert "GEMINI_API_KEY=test-key-abc" in path.read_text(encoding="utf-8")
    assert os.environ.get("GEMINI_API_KEY") == "test-key-abc"
    assert gemini_configured()
