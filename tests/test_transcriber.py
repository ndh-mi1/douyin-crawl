"""Unit tests for Phase 3: transcription (mocked Whisper)."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from core.errors import TranscriptionError
from core.transcriber import (
    TranscriptSegment,
    WhisperModelHolder,
    _resolve_device_and_compute,
    reset_default_holder,
    segments_from_json,
    segments_to_json,
    transcribe_audio,
)


@pytest.fixture(autouse=True)
def _reset_holder() -> None:
    reset_default_holder()
    yield
    reset_default_holder()


@pytest.fixture
def sample_wav(tmp_path: Path) -> Path:
    path = tmp_path / "speech.wav"
    path.write_bytes(b"RIFF....WAVEfmt ")
    return path


def test_transcript_segment_roundtrip_dict() -> None:
    seg = TranscriptSegment(0.0, 1.5, "你好", translation=None)
    restored = TranscriptSegment.from_dict(seg.to_dict())
    assert restored.start == 0.0
    assert restored.end == 1.5
    assert restored.text == "你好"
    assert restored.translation is None


def test_segments_json_serialization(tmp_path: Path) -> None:
    segments = [
        TranscriptSegment(0.0, 1.0, "一段"),
        TranscriptSegment(1.0, 2.0, "二段", translation="hai doan"),
    ]
    path = tmp_path / "t.json"
    written = segments_to_json(segments, path)
    loaded = segments_from_json(written)
    assert len(loaded) == 2
    assert loaded[0].text == "一段"
    assert loaded[1].translation == "hai doan"
    assert loaded[0].start == 0.0
    assert loaded[1].end == 2.0


def test_segments_to_json_refuses_overwrite(tmp_path: Path) -> None:
    path = tmp_path / "t.json"
    path.write_text("[]", encoding="utf-8")
    with pytest.raises(TranscriptionError, match="Refusing to overwrite"):
        segments_to_json([TranscriptSegment(0, 1, "x")], path)


def test_resolve_device_auto_without_cuda() -> None:
    fake_ct2 = MagicMock()
    fake_ct2.get_cuda_device_count.return_value = 0
    with patch.dict(sys.modules, {"ctranslate2": fake_ct2}):
        device, compute = _resolve_device_and_compute("auto", "float16")
    assert device == "cpu"
    assert compute == "int8"


def test_resolve_device_cuda_requested_falls_back() -> None:
    fake_ct2 = MagicMock()
    fake_ct2.get_cuda_device_count.return_value = 0
    with patch.dict(sys.modules, {"ctranslate2": fake_ct2}):
        device, compute = _resolve_device_and_compute("cuda", "float16")
    assert device == "cpu"
    assert compute == "int8"


def test_resolve_device_cpu_maps_float16_to_int8() -> None:
    device, compute = _resolve_device_and_compute("cpu", "float16")
    assert device == "cpu"
    assert compute == "int8"


def test_transcribe_missing_audio(tmp_path: Path) -> None:
    with pytest.raises(TranscriptionError, match="does not exist"):
        transcribe_audio(tmp_path / "none.wav")


def test_transcribe_empty_audio(tmp_path: Path) -> None:
    empty = tmp_path / "empty.wav"
    empty.write_bytes(b"")
    with pytest.raises(TranscriptionError, match="empty"):
        transcribe_audio(empty)


def test_normalize_collapses_cjk_spaces() -> None:
    from core.transcriber import normalize_transcript_text

    assert normalize_transcript_text(" 你 好 世界 ") == "你好世界"
    assert normalize_transcript_text("hello  world") == "hello world"


def test_transcribe_success_mocked(sample_wav: Path) -> None:
    fake_segments = [
        SimpleNamespace(start=0.0, end=1.2, text=" 你好 "),
        SimpleNamespace(start=1.2, end=2.0, text="世界"),
        SimpleNamespace(start=2.0, end=2.5, text="   "),
    ]
    fake_model = MagicMock()
    fake_model.transcribe.return_value = (iter(fake_segments), SimpleNamespace())

    holder = WhisperModelHolder(
        model_size="tiny",
        device="cpu",
        compute_type="int8",
        model_factory=lambda *a, **k: fake_model,
    )
    results = transcribe_audio(sample_wav, language="zh", holder=holder)

    assert len(results) == 2
    assert results[0].text == "你好"
    assert results[0].start == 0.0
    assert results[0].end == 1.2
    assert results[1].text == "世界"
    assert results[0].translation is None
    fake_model.transcribe.assert_called_once()
    # Second call reuses the same loaded model
    fake_model.transcribe.return_value = (
        iter([SimpleNamespace(start=0.0, end=0.5, text="再来")]),
        SimpleNamespace(),
    )
    again = transcribe_audio(sample_wav, holder=holder)
    assert again[0].text == "再来"
    assert fake_model.transcribe.call_count == 2


def test_transcribe_empty_transcript_error(sample_wav: Path) -> None:
    fake_model = MagicMock()
    fake_model.transcribe.return_value = (iter([]), SimpleNamespace())
    holder = WhisperModelHolder(
        model_factory=lambda *a, **k: fake_model,
        device="cpu",
        compute_type="int8",
    )
    with pytest.raises(TranscriptionError, match="no speech segments"):
        transcribe_audio(sample_wav, holder=holder)


def test_model_load_failure_becomes_transcription_error(sample_wav: Path) -> None:
    def boom(*_a, **_k):
        raise RuntimeError("invalid model name")

    holder = WhisperModelHolder(
        model_size="not-a-real-model",
        device="cpu",
        compute_type="int8",
        model_factory=boom,
    )
    with pytest.raises(TranscriptionError, match="Failed to load Whisper model"):
        transcribe_audio(sample_wav, holder=holder)


def test_cuda_load_fallback_to_cpu(sample_wav: Path) -> None:
    calls: list[tuple[str, str]] = []

    def factory(_model_size, device="cpu", compute_type="int8"):
        calls.append((device, compute_type))
        if device == "cuda":
            raise RuntimeError("no GPU")
        fake = MagicMock()
        fake.transcribe.return_value = (
            iter([SimpleNamespace(start=0.0, end=1.0, text="ok")]),
            SimpleNamespace(),
        )
        return fake

    with patch(
        "core.transcriber._resolve_device_and_compute",
        return_value=("cuda", "float16"),
    ):
        holder = WhisperModelHolder(
            model_size="tiny",
            device="cuda",
            compute_type="float16",
            model_factory=factory,
        )
        results = transcribe_audio(sample_wav, holder=holder)

    assert results[0].text == "ok"
    assert ("cuda", "float16") in calls
    assert ("cpu", "int8") in calls
    assert holder.resolved_device == "cpu"


def test_missing_faster_whisper_import(sample_wav: Path) -> None:
    holder = WhisperModelHolder(device="cpu", compute_type="int8")
    import builtins

    real_import = builtins.__import__

    def guarded(name, *args, **kwargs):
        if name == "faster_whisper" or name.startswith("faster_whisper."):
            raise ImportError("nope")
        return real_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=guarded):
        with pytest.raises(TranscriptionError, match="could not be imported"):
            holder.get_model()
