"""Shared test fixtures."""

from __future__ import annotations

import pytest

import config


@pytest.fixture(autouse=True)
def _pin_software_encoder(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Keep renders on libx264 during tests.

    The default ``auto`` setting probes hardware encoders by really running
    FFmpeg, which would make the assertions depend on the machine.
    """
    monkeypatch.setattr(config, "OUTPUT_VIDEO_ENCODER", "libx264", raising=False)
