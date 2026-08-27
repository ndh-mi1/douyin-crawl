"""Unit tests for Phase 6: local TTS timeline (mocked synthesis / FFmpeg)."""

from __future__ import annotations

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
