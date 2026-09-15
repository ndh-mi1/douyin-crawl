"""Edge TTS batch concurrency: overlap, ordering, and per-sentence failures."""

from __future__ import annotations

import asyncio
import types
from pathlib import Path
from unittest.mock import patch

import config
from core.transcriber import TranscriptSegment
from core.tts import _synthesize_edge_batch, build_dub_track


def _fake_edge_module(recorder: list[tuple[str, str]], *, fail_texts=frozenset()):
    """Minimal stand-in for the edge_tts package used by the batch synthesizer."""

    class FakeCommunicate:
        def __init__(self, text, voice, rate="+0%", pitch="+0Hz"):
            self.text = text
            self.voice = voice

        async def save(self, path):
            recorder.append(("start", self.text))
            await asyncio.sleep(0.05)
            if self.text in fail_texts:
                recorder.append(("fail", self.text))
                raise RuntimeError("No audio was received")
            Path(path).write_bytes(b"ID3FAKEMP3")
            recorder.append(("done", self.text))

    module = types.ModuleType("edge_tts")
    module.Communicate = FakeCommunicate
    return module


def _to_wav(_src: Path, dest: Path) -> Path:
    dest.write_bytes(b"RIFFWAV")
    return dest.resolve()


def _silence(dest: Path, **_kwargs) -> Path:
    dest.write_bytes(b"RIFFSILENCE")
    return dest.resolve()


def test_edge_batch_synthesizes_concurrently(tmp_path: Path, monkeypatch) -> None:
    """With a semaphore of 4, four sentences overlap instead of queueing."""
    monkeypatch.setattr(config, "TTS_EDGE_CONCURRENCY", 4, raising=False)
    recorder: list[tuple[str, str]] = []
    items = [(f"cau {i}", tmp_path / f"utt_{i}.wav") for i in range(4)]

    with (
        patch.dict("sys.modules", {"edge_tts": _fake_edge_module(recorder)}),
        patch("core.tts._ffmpeg_to_wav", side_effect=_to_wav),
        patch("core.tts._write_silent_wav", side_effect=_silence),
    ):
        _synthesize_edge_batch(items)

    assert [t for kind, t in recorder if kind == "start"] == [
        "cau 0",
        "cau 1",
        "cau 2",
        "cau 3",
    ]
    # All four started before the first one finished, which only happens if
    # they really ran together.
    first_done = next(i for i, (kind, _t) in enumerate(recorder) if kind == "done")
    assert first_done >= 4
    for _text, path in items:
        assert path.read_bytes() == b"RIFFWAV"


def test_edge_batch_is_sequential_when_concurrency_is_one(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(config, "TTS_EDGE_CONCURRENCY", 1, raising=False)
    recorder: list[tuple[str, str]] = []
    items = [(f"cau {i}", tmp_path / f"utt_{i}.wav") for i in range(3)]

    with (
        patch.dict("sys.modules", {"edge_tts": _fake_edge_module(recorder)}),
        patch("core.tts._ffmpeg_to_wav", side_effect=_to_wav),
        patch("core.tts._write_silent_wav", side_effect=_silence),
    ):
        _synthesize_edge_batch(items)

    assert [kind for kind, _t in recorder] == ["start", "done"] * 3


def test_edge_batch_survives_one_bad_sentence(tmp_path: Path, monkeypatch) -> None:
    """The failing line falls back to silence; its neighbours still get audio."""
    monkeypatch.setattr(config, "TTS_EDGE_CONCURRENCY", 4, raising=False)
    recorder: list[tuple[str, str]] = []
    items = [(f"cau {i}", tmp_path / f"utt_{i}.wav") for i in range(3)]

    with (
        patch.dict(
            "sys.modules",
            {"edge_tts": _fake_edge_module(recorder, fail_texts={"cau 1"})},
        ),
        patch("core.tts._ffmpeg_to_wav", side_effect=_to_wav),
        patch("core.tts._write_silent_wav", side_effect=_silence),
    ):
        _synthesize_edge_batch(items)

    assert items[0][1].read_bytes() == b"RIFFWAV"
    assert items[2][1].read_bytes() == b"RIFFWAV"
    assert items[1][1].read_bytes() == b"RIFFSILENCE"
    # Every retry was spent on the bad line only.
    assert sum(1 for kind, t in recorder if kind == "fail" and t == "cau 1") >= 1


def test_build_dub_track_keeps_clip_order_under_concurrency(
    tmp_path: Path, monkeypatch
) -> None:
    """Concurrency must not reshuffle the timeline: clip N still belongs to cue N."""
    monkeypatch.setattr(config, "TTS_EDGE_CONCURRENCY", 4, raising=False)
    monkeypatch.setattr(config, "TTS_BACKEND", "edge", raising=False)
    segs = [
        TranscriptSegment(0.0, 1.0, "a", translation="cau 0"),
        TranscriptSegment(2.0, 3.0, "b", translation="cau 1"),
        TranscriptSegment(4.0, 5.0, "c", translation="cau 2"),
    ]
    recorder: list[tuple[str, str]] = []

    def fake_assemble(_clips, dest: Path, _duration, *, sample_rate):
        dest.write_bytes(b"RIFF")
        return dest.resolve()

    with (
        patch.dict("sys.modules", {"edge_tts": _fake_edge_module(recorder)}),
        patch("core.tts._ffmpeg_to_wav", side_effect=_to_wav),
        patch("core.tts.get_media_duration", return_value=0.8),
        patch(
            "core.tts._apply_atempo",
            side_effect=lambda s, d, speed: (d.write_bytes(b"FIT"), d.resolve())[1],
        ),
        patch("core.tts._assemble_timeline", side_effect=fake_assemble),
        patch("core.tts._wav_sample_rate", return_value=24000),
    ):
        result = build_dub_track(segs, tmp_path / "dub.wav", work_dir=tmp_path / "clips")

    assert [seg.translation for seg in result.timed_segments] == [
        "cau 0",
        "cau 1",
        "cau 2",
    ]
    starts = [seg.start for seg in result.timed_segments]
    assert starts == sorted(starts)
