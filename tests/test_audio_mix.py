"""Tests for audio mix filter graph."""

from __future__ import annotations

from unittest.mock import patch

from core.audio_mix import build_dub_mix_filter


def test_build_dub_mix_filter_enhanced() -> None:
    with patch("core.audio_mix.config.MIX_QUALITY_ENHANCE", True):
        with patch("core.audio_mix.config.MIX_SIDECHAIN_DUCK", True):
            graph = build_dub_mix_filter(0.38, 1.12)
    assert "sidechaincompress" in graph
    assert "acompressor" in graph
    assert "highpass" in graph
    assert "loudnorm" in graph
    assert "[aout]" in graph


def test_build_dub_mix_filter_simple() -> None:
    with patch("core.audio_mix.config.MIX_QUALITY_ENHANCE", False):
        graph = build_dub_mix_filter(0.06, 1.0)
    assert "amix=inputs=2" in graph
    assert "sidechaincompress" not in graph
