"""Unit tests for Phase 6: local TTS timeline (mocked synthesis / FFmpeg)."""

from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.errors import TTSError
from core.transcriber import TranscriptSegment
from core.tts import (
    _atempo_filters,
    _prefer_vietnamese_voice,
    _synthesize_espeak_batch,
    build_dub_track,
    resolve_tts_backend,
    synthesize_utterance,
)


def test_schedule_natural_prefers_full_speech(tmp_path: Path) -> None:
    from core.tts import _schedule_natural_clips

    raw = tmp_path / "raw.wav"
    fit = tmp_path / "fit.wav"
    raw.write_bytes(b"RIFF")
    seg = TranscriptSegment(0.0, 0.5, "a", translation="xin chào rất dài")

    with (
        patch("core.tts.get_media_duration", side_effect=lambda p: 1.2 if "raw" in p.name else 1.2),
        patch("core.tts._apply_atempo", side_effect=lambda s, d, speed: (d.write_bytes(b"FIT"), d.resolve())[1]),
    ):
        placed = _schedule_natural_clips(
            [(seg, raw, fit)],
            total_duration=3.0,
            max_tempo=1.2,
        )

    assert len(placed) == 1
    start, end, path = placed[0]
    assert start == 0.0
    assert end > start
    assert path == fit.resolve()


def test_schedule_keeps_cues_ordered_at_the_end_of_the_clip(tmp_path: Path) -> None:
    """Backlog pushed the last cue past the clip end, giving end < start.

    The ASS writer then rejected the whole subtitle file and the job died at 88%.
    """
    from core.tts import _schedule_natural_clips

    items = []
    for index, seg in enumerate(
        [
            TranscriptSegment(60.0, 66.0, "a", translation="câu một rất dài"),
            TranscriptSegment(66.4, 69.6, "b", translation="câu hai cũng dài"),
        ]
    ):
        raw = tmp_path / f"raw{index}.wav"
        fit = tmp_path / f"fit{index}.wav"
        raw.write_bytes(b"RIFF")
        items.append((seg, raw, fit))

    with (
        patch("core.tts.get_media_duration", return_value=9.0),
        patch(
            "core.tts._apply_atempo",
            side_effect=lambda s, d, speed: (d.write_bytes(b"FIT"), d.resolve())[1],
        ),
    ):
        placed = _schedule_natural_clips(items, total_duration=70.9, max_tempo=1.2)

    for start, end, _path in placed:
        assert end > start, f"cue ends before it starts: {start} → {end}"
        assert start <= 70.9


def test_schedule_never_pulls_line_across_long_silence(tmp_path: Path) -> None:
    """A line spoken at 122s must not be dubbed at 24s just because the gap is free."""
    from core.tts import _schedule_natural_clips

    items = []
    for index, seg in enumerate(
        [
            TranscriptSegment(16.26, 27.77, "a", translation="câu một rất dài"),
            TranscriptSegment(121.98, 125.50, "b", translation="câu hai rất dài"),
            TranscriptSegment(125.70, 129.58, "c", translation="câu ba"),
        ]
    ):
        raw = tmp_path / f"raw{index}.wav"
        fit = tmp_path / f"fit{index}.wav"
        raw.write_bytes(b"RIFF")
        items.append((seg, raw, fit))

    # Each clip outgrows its slot, which is what used to trigger the early pull.
    with (
        patch("core.tts.get_media_duration", return_value=6.29),
        patch(
            "core.tts._apply_atempo",
            side_effect=lambda s, d, speed: (d.write_bytes(b"FIT"), d.resolve())[1],
        ),
    ):
        placed = _schedule_natural_clips(
            items,
            total_duration=433.9,
            max_tempo=1.2,
        )

    second_start = placed[1][0]
    assert second_start >= 121.98 - 0.6, f"line dragged {121.98 - second_start:.1f}s early"


def test_dub_catches_up_across_back_to_back_cues(tmp_path: Path) -> None:
    """Vietnamese runs longer than Chinese; the lag must not snowball each cue."""
    from core.tts import _schedule_natural_clips

    # Seven contiguous ~2s cues, each needing ~2.5s of speech: the shape that
    # used to leave the dub 4.8s behind the original by the last line.
    cues = [TranscriptSegment(i * 2.0, i * 2.0 + 2.0, "zh") for i in range(7)]
    items = []
    for index, seg in enumerate(cues):
        raw = tmp_path / f"raw{index}.wav"
        fit = tmp_path / f"fit{index}.wav"
        raw.write_bytes(b"RIFF")
        items.append((seg, raw, fit))

    speeds: dict[Path, float] = {}

    def fake_atempo(src: Path, dest: Path, speed: float) -> Path:
        speeds[dest.resolve()] = speed
        dest.write_bytes(b"FIT")
        return dest.resolve()

    def fake_duration(path: Path) -> float:
        resolved = Path(path).resolve()
        return 2.5 / speeds.get(resolved, 1.0)

    with (
        patch("core.tts.get_media_duration", side_effect=fake_duration),
        patch("core.tts._apply_atempo", side_effect=fake_atempo),
    ):
        placed = _schedule_natural_clips(items, total_duration=20.0, max_tempo=1.2)

    lag = placed[-1][0] - cues[-1].start
    assert lag < 1.6, f"dub drifted {lag:.2f}s behind the original speech"


def test_atempo_filters_chains_above_two() -> None:
    filt = _atempo_filters(3.5)
    assert "atempo=2.000000" in filt
    assert filt.count("atempo=") == 2


def test_prefer_vietnamese_voice() -> None:
    class V:
        def __init__(self, id_: str, name: str) -> None:
            self.id = id_
            self.name = name
            self.languages = []

    voices = [
        V("HKEY_en", "Microsoft Zira"),
        V("HKEY_vi", "Microsoft An - Vietnamese"),
    ]
    chosen = _prefer_vietnamese_voice(voices)
    assert chosen is not None
    assert "vi" in chosen.id.lower() or "vietnam" in chosen.name.lower()


def test_resolve_backend_prefers_edge(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("core.tts.config.TTS_BACKEND", "edge")
    assert resolve_tts_backend() == "edge"


def test_resolve_backend_prefers_piper(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("core.tts.config.TTS_BACKEND", "piper")
    monkeypatch.setattr(
        "core.tts.find_piper_model",
        lambda: Path(r"C:\fake\vi.onnx"),
    )
    assert resolve_tts_backend() == "piper"


def test_resolve_backend_auto_falls_to_piper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("core.tts.config.TTS_BACKEND", "auto")
    monkeypatch.setattr(
        "core.tts.find_piper_model",
        lambda: Path(r"C:\fake\vi.onnx"),
    )

    import builtins

    real_import = builtins.__import__

    def guarded(name, *args, **kwargs):
        if name == "edge_tts" or name.startswith("edge_tts."):
            raise ImportError("no edge")
        return real_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=guarded):
        assert resolve_tts_backend() == "piper"


def test_synthesize_edge_batch_mocked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from core.tts import _synthesize_edge_batch

    out = tmp_path / "a.wav"
    mp3 = out.with_suffix(".mp3")

    class FakeCommunicate:
        def __init__(self, text, voice, rate="+0%", pitch="+0Hz"):
            self.text = text
            self.voice = voice

        async def save(self, path: str) -> None:
            Path(path).write_bytes(b"ID3FAKEMP3")

    fake_edge = MagicMock()
    fake_edge.Communicate = FakeCommunicate

    def fake_to_wav(src: Path, dest: Path) -> Path:
        dest.write_bytes(b"RIFFWAV")
        return dest.resolve()

    monkeypatch.setattr("core.tts.config.TTS_EDGE_VOICE", "vi-VN-NamMinhNeural")
    with (
        patch.dict("sys.modules", {"edge_tts": fake_edge}),
        patch("core.tts._ffmpeg_to_wav", side_effect=fake_to_wav),
    ):
        _synthesize_edge_batch([("xin chào", out)])
    assert out.read_bytes().startswith(b"RIFF")
    assert not mp3.exists()


def test_synthesize_edge_recovers_by_switching_voice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Edge refusing one sentence must not leave a silent clip."""
    from core.tts import _synthesize_edge_batch

    out = tmp_path / "a.wav"
    used_voices: list[str] = []

    class FlakyCommunicate:
        def __init__(self, text, voice, rate="+0%", pitch="+0Hz"):
            self.voice = voice
            self.rate = rate

        async def save(self, path: str) -> None:
            used_voices.append(self.voice)
            if self.voice == "vi-VN-NamMinhNeural":
                raise RuntimeError("No audio was received.")
            Path(path).write_bytes(b"ID3FAKEMP3")

    fake_edge = MagicMock()
    fake_edge.Communicate = FlakyCommunicate

    def fake_to_wav(src: Path, dest: Path) -> Path:
        dest.write_bytes(b"RIFFWAV")
        return dest.resolve()

    monkeypatch.setattr("core.tts.config.TTS_EDGE_VOICE", "vi-VN-NamMinhNeural")
    monkeypatch.setattr(
        "core.tts.config.TTS_EDGE_VOICE_FALLBACK", "vi-VN-HoaiMyNeural"
    )
    with (
        patch.dict("sys.modules", {"edge_tts": fake_edge}),
        patch("core.tts._ffmpeg_to_wav", side_effect=fake_to_wav),
    ):
        _synthesize_edge_batch([("xin chào", out)])

    assert used_voices[-1] == "vi-VN-HoaiMyNeural"
    assert out.read_bytes().startswith(b"RIFFWAV")


def test_synthesize_edge_times_out_a_stalled_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A stalled Edge websocket must cost a timeout, not freeze the job."""
    import asyncio

    from core.tts import _synthesize_edge_batch

    out = tmp_path / "a.wav"
    calls: list[str] = []

    class StallingCommunicate:
        def __init__(self, text, voice, rate="+0%", pitch="+0Hz"):
            self.voice = voice

        async def save(self, path: str) -> None:
            calls.append(self.voice)
            if len(calls) == 1:
                await asyncio.sleep(30)
            Path(path).write_bytes(b"ID3FAKEMP3")

    fake_edge = MagicMock()
    fake_edge.Communicate = StallingCommunicate

    def fake_to_wav(src: Path, dest: Path) -> Path:
        dest.write_bytes(b"RIFFWAV")
        return dest.resolve()

    monkeypatch.setattr("core.tts.config.TTS_EDGE_ATTEMPT_TIMEOUT_S", 5.0)
    with (
        patch.dict("sys.modules", {"edge_tts": fake_edge}),
        patch("core.tts._ffmpeg_to_wav", side_effect=fake_to_wav),
    ):
        started = time.monotonic()
        _synthesize_edge_batch([("xin chào", out)])
        elapsed = time.monotonic() - started

    assert len(calls) >= 2, "stalled attempt should be abandoned and retried"
    assert elapsed < 25, f"timeout did not fire, took {elapsed:.1f}s"
    assert out.read_bytes().startswith(b"RIFFWAV")


def test_resolve_backend_prefers_espeak(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("core.tts.config.TTS_BACKEND", "espeak")
    assert resolve_tts_backend() == "espeak"


def test_synthesize_espeak_batch_mocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    out = tmp_path / "a.wav"

    def fake_run(cmd, **kwargs):
        Path(cmd[cmd.index("-w") + 1]).write_bytes(b"RIFFESPEAK")
        return MagicMock(returncode=0, stderr="", stdout="")

    monkeypatch.setattr("core.tts.find_espeak", lambda: "espeak-ng")
    with patch("core.tts.subprocess.run", side_effect=fake_run) as run_mock:
        _synthesize_espeak_batch([("xin chào", out)])
    assert out.read_bytes().startswith(b"RIFF")
    cmd = run_mock.call_args.args[0]
    assert cmd[0] == "espeak-ng"
    assert "-v" in cmd and "vi" in cmd

    with pytest.raises(TTSError, match="empty"):
        synthesize_utterance("  ", tmp_path / "out.wav")


def test_synthesize_refuses_overwrite(tmp_path: Path) -> None:
    out = tmp_path / "out.wav"
    out.write_bytes(b"RIFF")
    with pytest.raises(TTSError, match="Refusing to overwrite"):
        synthesize_utterance("xin chào", out)


def test_build_dub_track_no_translations(tmp_path: Path) -> None:
    segs = [TranscriptSegment(0.0, 1.0, "中文", translation=None)]
    with pytest.raises(TTSError, match="No translated"):
        build_dub_track(segs, tmp_path / "dub.wav")


def test_build_dub_track_mocked(tmp_path: Path) -> None:
    segs = [
        TranscriptSegment(0.5, 1.5, "你好", translation="xin chào"),
        TranscriptSegment(2.0, 3.0, "世界", translation="thế giới"),
    ]
    out = tmp_path / "dub.wav"
    work = tmp_path / "clips"

    def fake_synth(text: str, path: Path) -> Path:
        path.write_bytes(b"RIFF....WAVEfmt ")
        return path.resolve()

    def fake_duration(path: Path) -> float:
        # Short clips so tempo fit is a no-op copy.
        return 0.4

    run_calls: list[list[str]] = []

    def fake_run(cmd, **_kwargs):
        run_calls.append(cmd)
        Path(cmd[-1]).write_bytes(b"RIFFMIXED")
        return MagicMock(returncode=0, stderr="", stdout="")

    with (
        patch("core.tts.get_media_duration", side_effect=fake_duration),
        patch("core.tts.require_ffmpeg", return_value="ffmpeg"),
        patch("core.tts.subprocess.run", side_effect=fake_run),
    ):
        result = build_dub_track(
            segs,
            out,
            work_dir=work,
            total_duration=4.0,
            synthesize=fake_synth,
        )

    assert result.path == out.resolve()
    assert out.is_file()
    assert len(result.timed_segments) == 2
    assert result.timed_segments[0].translation == "xin chào"
    assert result.timed_segments[0].start == 0.5
    assert abs(result.timed_segments[0].end - 0.9) < 0.05
    assert len(run_calls) == 1
    assemble = run_calls[0]
    assert assemble[0] == "ffmpeg"
    assert "anullsrc=" in " ".join(assemble)
    assert "-filter_complex" in assemble
    fc = assemble[assemble.index("-filter_complex") + 1]
    assert "adelay=500[a1];" in fc or "adelay=500[a1]" in fc
    assert "adelay=2000" in fc
    assert "amix=inputs=3" in fc
    # Filter chains must be semicolon-separated for FFmpeg.
    assert "[a1];" in fc or fc.count("adelay=") == 1

def test_build_dub_track_ffmpeg_failure(tmp_path: Path) -> None:
    segs = [TranscriptSegment(0.0, 1.0, "a", translation="xin chào")]

    def fake_synth(text: str, path: Path) -> Path:
        path.write_bytes(b"RIFF")
        return path.resolve()

    with (
        patch("core.tts.get_media_duration", return_value=0.3),
        patch("core.tts.require_ffmpeg", return_value="ffmpeg"),
        patch(
            "core.tts.subprocess.run",
            return_value=MagicMock(returncode=1, stderr="boom", stdout=""),
        ),
    ):
        with pytest.raises(TTSError, match="assembling dub"):
            build_dub_track(
                segs,
                tmp_path / "dub.wav",
                work_dir=tmp_path / "clips",
                synthesize=fake_synth,
            )


def test_synthesize_utterance_mocked(tmp_path: Path) -> None:
    out = tmp_path / "say.wav"

    class FakeEngine:
        def __init__(self) -> None:
            self.saved = None

        def setProperty(self, *_a, **_k) -> None:
            return None

        def getProperty(self, name: str):
            if name == "voices":
                return []
            return None

        def save_to_file(self, text: str, path: str) -> None:
            self.saved = (text, path)
            Path(path).write_bytes(b"RIFFTTS")

        def runAndWait(self) -> None:
            return None

        def stop(self) -> None:
            return None

    fake_mod = MagicMock()
    fake_mod.init.return_value = FakeEngine()

    with patch.dict("sys.modules", {"pyttsx3": fake_mod}):
        # Force re-import path inside function uses import pyttsx3
        path = synthesize_utterance("xin chào", out)

    assert path == out.resolve()
    assert out.read_bytes().startswith(b"RIFF")


def test_resolve_edge_voice_and_prosody() -> None:
    from core.tts import resolve_edge_voice_and_prosody

    # Male defaults
    v, r, p = resolve_edge_voice_and_prosody("vi-VN-NamMinhNeural", "default")
    assert v == "vi-VN-NamMinhNeural"
    assert r == "+0%"
    assert p == "+0Hz"

    # Female defaults
    v, r, p = resolve_edge_voice_and_prosody("vi-VN-HoaiMyNeural", "default")
    assert v == "vi-VN-HoaiMyNeural"
    assert r == "+0%"
    assert p == "+0Hz"

    # Warm style
    v, r, p = resolve_edge_voice_and_prosody("vi-VN-NamMinhNeural", "warm")
    assert v == "vi-VN-NamMinhNeural"
    assert r == "-2%"
    assert p == "-4Hz"

    v, r, p = resolve_edge_voice_and_prosody("vi-VN-HoaiMyNeural", "warm")
    assert v == "vi-VN-HoaiMyNeural"
    assert r == "-2%"
    assert p == "-2Hz"

    # Fast style
    v, r, p = resolve_edge_voice_and_prosody("vi-VN-NamMinhNeural", "fast")
    assert v == "vi-VN-NamMinhNeural"
    assert r == "+10%"
    assert p == "+2Hz"

    v, r, p = resolve_edge_voice_and_prosody("vi-VN-HoaiMyNeural", "fast")
    assert v == "vi-VN-HoaiMyNeural"
    assert r == "+10%"
    assert p == "+2Hz"

    # Rate override takes precedence over style rate
    v, r, p = resolve_edge_voice_and_prosody("vi-VN-HoaiMyNeural", "warm", rate_override="+5%")
    assert r == "+5%"
    assert p == "-2Hz"


def test_build_dub_track_passes_voice_and_pitch(tmp_path: Path) -> None:
    out = tmp_path / "dub.wav"
    segments = [TranscriptSegment(0.0, 2.0, "hi", translation="xin chào")]

    calls = []
    def fake_synth_batch(items, *, voice=None, rate=None, pitch=None):
        calls.append((voice, rate, pitch))
        for _, path in items:
            path.write_bytes(b"RIFF" + b"\x00" * 100)

    with (
        patch("core.tts.resolve_tts_backend", return_value="edge"),
        patch("core.tts._synthesize_edge_batch", side_effect=fake_synth_batch),
        patch("core.tts.get_media_duration", return_value=1.5),
        patch("core.tts._assemble_timeline", side_effect=lambda clips, out, dur, **kw: (out.write_bytes(b"RIFFOUT"), out)[1]),
    ):
        result = build_dub_track(
            segments,
            out,
            voice="vi-VN-HoaiMyNeural",
            edge_rate="+10%",
            edge_pitch="+2Hz",
        )

    assert result.path.is_file()
    assert len(calls) == 1
    assert calls[0] == ("vi-VN-HoaiMyNeural", "+10%", "+2Hz")

