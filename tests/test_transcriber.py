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


def test_clamp_asr_segment_timestamps() -> None:
    from core.transcriber import clamp_asr_segment_timestamps

    long = TranscriptSegment(
        92.57,
        373.86,
        "最后多说一句",
        translation="Cuối cùng",
    )
    out = clamp_asr_segment_timestamps([long])
    assert len(out) == 1
    assert out[0].end - out[0].start < 20.0
    assert out[0].end < 110.0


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


def test_silent_clip_yields_no_cues_instead_of_failing_the_job(
    sample_wav: Path,
) -> None:
    """A clip with no speech at all should ship as-is, not kill the channel run."""
    fake_model = MagicMock()
    fake_model.transcribe.return_value = (iter([]), SimpleNamespace())
    holder = WhisperModelHolder(
        model_factory=lambda *a, **k: fake_model,
        device="cpu",
        compute_type="int8",
    )
    assert transcribe_audio(sample_wav, holder=holder) == []


def test_music_only_clip_yields_no_cues_instead_of_an_error(sample_wav: Path) -> None:
    """Whisper doubting every cue means music, not a broken file."""
    fake_model = MagicMock()
    fake_model.transcribe.return_value = (
        iter(
            [
                SimpleNamespace(
                    start=0.0,
                    end=2.0,
                    text="中文字幕小组",
                    no_speech_prob=0.94,
                    avg_logprob=-1.6,
                )
            ]
        ),
        SimpleNamespace(),
    )
    holder = WhisperModelHolder(
        model_factory=lambda *a, **k: fake_model,
        device="cpu",
        compute_type="int8",
    )
    assert transcribe_audio(sample_wav, holder=holder) == []


def test_confident_cue_survives_the_low_confidence_filter(sample_wav: Path) -> None:
    fake_model = MagicMock()
    fake_model.transcribe.return_value = (
        iter(
            [
                SimpleNamespace(
                    start=0.0,
                    end=2.0,
                    text="你好，今天天气不错",
                    no_speech_prob=0.05,
                    avg_logprob=-0.3,
                )
            ]
        ),
        SimpleNamespace(),
    )
    holder = WhisperModelHolder(
        model_factory=lambda *a, **k: fake_model,
        device="cpu",
        compute_type="int8",
    )
    segments = transcribe_audio(sample_wav, holder=holder)
    assert [s.text for s in segments] == ["你好，今天天气不错"]


def test_drop_hallucinated_segments() -> None:
    from core.transcriber import drop_hallucinated_segments

    segments = [
        TranscriptSegment(start=0.0, end=2.0, text="中文字幕小组"),
        TranscriptSegment(start=2.0, end=4.0, text="中文字幕提供者不得翻唱或使用。"),
        TranscriptSegment(start=4.0, end=6.0, text="请订阅我的频道"),
        TranscriptSegment(start=6.0, end=8.0, text="Thank you"),
        TranscriptSegment(start=8.0, end=10.0, text="这台车我洗了三个小时"),
    ]
    kept = drop_hallucinated_segments(segments)
    assert [s.text for s in kept] == ["这台车我洗了三个小时"]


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
        with pytest.raises(TranscriptionError, match="pip install faster-whisper"):
            holder.get_model()


def test_blocked_dll_is_explained_instead_of_advising_a_reinstall() -> None:
    """Smart App Control blocks PyAV's DLLs; reinstalling faster-whisper won't help."""
    from core.transcriber import _import_failure_message

    msg = _import_failure_message(
        ImportError(
            "DLL load failed while importing sidedata: "
            "An Application Control policy has blocked this file."
        )
    )
    assert "Smart App Control" in msg
    assert 'av<18' in msg


def test_auto_device_uses_cpu_when_cuda_probe_fails() -> None:
    with (
        patch("ctranslate2.get_cuda_device_count", return_value=1),
        patch("core.cuda_probe.cuda_usable", return_value=False),
    ):
        assert _resolve_device_and_compute("auto", "float16") == ("cpu", "int8")


def test_auto_device_uses_cuda_when_probe_passes() -> None:
    with (
        patch("ctranslate2.get_cuda_device_count", return_value=1),
        patch("core.cuda_probe.cuda_usable", return_value=True),
    ):
        assert _resolve_device_and_compute("auto", "float16") == ("cuda", "float16")


def test_cuda_probe_caches_verdict(tmp_path: Path) -> None:
    from core import cuda_probe

    calls: list[int] = []

    def fake_run(timeout_s: int) -> bool:
        calls.append(timeout_s)
        return False

    with (
        patch.object(cuda_probe, "_cache_path", return_value=tmp_path / "probe.json"),
        patch.object(cuda_probe, "_run_probe", side_effect=fake_run),
    ):
        assert cuda_probe.cuda_usable() is False
        assert cuda_probe.cuda_usable() is False

    assert len(calls) == 1
