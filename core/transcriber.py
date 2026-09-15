"""Local speech-to-text via faster-whisper (Chinese ASR with timestamps)."""

from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

import config
from core.errors import TranscriptionError

logger = logging.getLogger(__name__)

HEARTBEAT_INTERVAL_S = 20.0

# Whisper often inserts spaces between CJK characters; strip those.
_CJK_SPACE_RE = re.compile(
    r"(?<=[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff])\s+(?=[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff])"
)


def normalize_transcript_text(text: str) -> str:
    """Normalize ASR text for Chinese dialogue (collapse CJK spaces, trim)."""
    cleaned = (text or "").replace("\u3000", " ").strip()
    cleaned = _CJK_SPACE_RE.sub("", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return cleaned.strip()


@dataclass
class TranscriptSegment:
    """One timed speech segment. Timestamps must be preserved across stages."""

    start: float
    end: float
    text: str
    translation: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict[str, Any]) -> "TranscriptSegment":
        return TranscriptSegment(
            start=float(data["start"]),
            end=float(data["end"]),
            text=str(data["text"]),
            translation=data.get("translation"),
        )


def segments_to_json(
    segments: list[TranscriptSegment],
    path: str | Path,
    *,
    overwrite: bool = False,
) -> Path:
    """Serialize segments to UTF-8 JSON (list of objects)."""
    destination = Path(path).expanduser()
    if destination.exists():
        if not overwrite:
            raise TranscriptionError(
                f"Refusing to overwrite existing file: {destination.resolve()}"
            )
        destination.unlink()
    destination.parent.mkdir(parents=True, exist_ok=True)
    payload = [seg.to_dict() for seg in segments]
    destination.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return destination.resolve()


def segments_from_json(path: str | Path) -> list[TranscriptSegment]:
    """Load segments from a JSON file written by segments_to_json."""
    source = Path(path).expanduser()
    if not source.is_file():
        raise TranscriptionError(f"Transcript JSON not found: {source}")
    try:
        raw = json.loads(source.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TranscriptionError(f"Invalid transcript JSON: {exc}") from exc
    if not isinstance(raw, list):
        raise TranscriptionError("Transcript JSON must be a list of segments.")
    return [TranscriptSegment.from_dict(item) for item in raw]


# Whisper invents these on music-only or silent audio: they come from subtitle
# credits in its training data, not from the clip. Matched loosely because the
# model varies the wording ("中文字幕小组", "中文字幕提供者不得翻唱或使用").
_HALLUCINATION_PATTERNS = (
    r"字幕",           # 字幕组 / 中文字幕 / 字幕由…提供
    r"翻譯|翻译",       # 翻译提供
    r"訂閱|订阅",       # 请订阅
    r"点赞|點贊|按讚",
    r"打赏|打賞",
    r"转发|轉發",
    r"明镜|明鏡",       # 请不吝点赞…支持明镜与点点栏目
    r"频道|頻道",
    r"公众号|公眾號",
    r"^\s*(thank you|thanks for watching|bye)\W*$",
    r"^\s*(谢谢观看|謝謝觀看|感谢观看|下期再见|下集再見)\W*$",
)
_HALLUCINATION_RE = re.compile("|".join(_HALLUCINATION_PATTERNS), re.IGNORECASE)


def is_likely_hallucination(text: str) -> bool:
    """True when a cue looks like Whisper's stock subtitle-credit filler."""
    stripped = (text or "").strip()
    if not stripped:
        return True
    return bool(_HALLUCINATION_RE.search(stripped))


def drop_hallucinated_segments(
    segments: list[TranscriptSegment],
) -> list[TranscriptSegment]:
    """
    Remove cues Whisper invented over music or silence.

    Music-only clips otherwise ship subtitles like "Nhóm phụ đề tiếng Trung"
    and a dub reading it aloud. Only drops cues matching known filler, so real
    dialogue mentioning a channel is kept when other real speech exists.
    """
    kept: list[TranscriptSegment] = []
    for seg in segments:
        if is_likely_hallucination(seg.text):
            logger.warning(
                "Dropping hallucinated ASR cue %.2f–%.2f: %r",
                float(seg.start),
                float(seg.end),
                (seg.text or "")[:60],
            )
            continue
        kept.append(seg)
    return kept


def clamp_asr_segment_timestamps(
    segments: list[TranscriptSegment],
) -> list[TranscriptSegment]:
    """
    Shorten ASR cues that span minutes of BGM/silence with little speech.

    Whisper sometimes assigns one timestamp to a short phrase over a long
    non-speech region — that breaks burned subs and TTS alignment.
    """
    max_dur = max(4.0, float(getattr(config, "WHISPER_MAX_SEGMENT_SEC", 18) or 18))
    min_cps = max(1.0, float(getattr(config, "WHISPER_MIN_CHARS_PER_SEC", 3.5) or 3.5))
    out: list[TranscriptSegment] = []
    for seg in segments:
        start = float(seg.start)
        end = float(seg.end)
        if end < start:
            end = start
        dur = end - start
        cjk_chars = len(re.sub(r"\s+", "", seg.text or ""))
        speech_dur = max(1.2, cjk_chars / min_cps)
        cap = min(max_dur, max(1.5, speech_dur * 1.3))
        if dur > cap + 0.4:
            new_end = start + cap
            logger.warning(
                "ASR segment clamped %.2f–%.2f (%.1fs) → %.2f–%.2f text=%r",
                start,
                end,
                dur,
                start,
                new_end,
                (seg.text or "")[:60],
            )
            end = new_end
        out.append(
            TranscriptSegment(
                start=start,
                end=end,
                text=seg.text,
                translation=seg.translation,
            )
        )
    return out


def _resolve_device_and_compute(
    device: str,
    compute_type: str,
) -> tuple[str, str]:
    """Resolve Whisper device/compute_type with CPU fallback."""
    requested = (device or "auto").strip().lower()
    compute = (compute_type or "float16").strip().lower()

    cuda_ok = False
    if requested in {"auto", "cuda"}:
        try:
            from ctranslate2 import get_cuda_device_count

            cuda_ok = int(get_cuda_device_count()) > 0
        except Exception:
            cuda_ok = False
        if cuda_ok and bool(getattr(config, "WHISPER_CUDA_PROBE", True)):
            from core.cuda_probe import cuda_usable

            cuda_ok = cuda_usable()

    if requested == "cuda" and not cuda_ok:
        logger.warning("CUDA requested but unavailable; falling back to CPU.")
        return "cpu", "int8" if compute in {"float16", "float32"} else compute

    if requested == "auto":
        if cuda_ok:
            return "cuda", compute if compute != "int8" else "float16"
        logger.info("No CUDA device detected; using CPU for Whisper.")
        return "cpu", "int8" if compute == "float16" else compute

    if requested == "cpu":
        if compute == "float16":
            return "cpu", "int8"
        return "cpu", compute

    return requested, compute


def _import_failure_message(exc: BaseException) -> str:
    """
    Explain *why* faster-whisper would not load.

    The common Windows case is not a missing package: Smart App Control blocks
    PyAV's DLLs, and the generic "pip install" advice sends people the wrong way.
    """
    detail = str(exc)
    if "Application Control policy" in detail or "blocked this file" in detail:
        return (
            "Windows Smart App Control đang chặn thư viện PyAV mà faster-whisper cần. "
            "Hạ PyAV về bản được cho phép: pip install \"av<18\" "
            "(hoặc tắt Smart App Control trong Windows Security). "
            f"Chi tiết: {detail}"
        )
    if "DLL load failed" in detail:
        return (
            "Một thư viện native của faster-whisper không nạp được. "
            "Thường do PyAV/CUDA runtime: thử pip install \"av<18\" "
            "và kiểm tra Visual C++ Redistributable. "
            f"Chi tiết: {detail}"
        )
    return (
        "Không import được faster-whisper. Cài bằng: pip install faster-whisper. "
        f"Chi tiết: {detail}"
    )


class WhisperModelHolder:
    """Load a faster-whisper model once per process (until reset)."""

    def __init__(
        self,
        model_size: str | None = None,
        device: str | None = None,
        compute_type: str | None = None,
        *,
        model_factory: Callable[..., Any] | None = None,
    ) -> None:
        self.model_size = model_size or config.WHISPER_MODEL
        self.device_setting = device or config.WHISPER_DEVICE
        self.compute_type_setting = compute_type or config.WHISPER_COMPUTE_TYPE
        self._model_factory = model_factory
        self._model: Any | None = None
        self.resolved_device: str | None = None
        self.resolved_compute_type: str | None = None

    def reset(self) -> None:
        self._model = None
        self.resolved_device = None
        self.resolved_compute_type = None

    @staticmethod
    def _build(factory: Callable[..., Any], model_size: str, device: str, compute_type: str) -> Any:
        """
        Load the model from the local cache first.

        faster-whisper resolves model names through Hugging Face, which can block
        for a long time when the network is slow or filtered. A cached model must
        never depend on that lookup.
        """
        try:
            return factory(
                model_size,
                device=device,
                compute_type=compute_type,
                local_files_only=True,
            )
        except TypeError:
            return factory(model_size, device=device, compute_type=compute_type)
        except Exception as exc:  # noqa: BLE001
            logger.info(
                "Whisper model %s not in local cache (%s); downloading.",
                model_size,
                exc,
            )
            return factory(model_size, device=device, compute_type=compute_type)

    def get_model(self) -> Any:
        if self._model is not None:
            return self._model

        device, compute_type = _resolve_device_and_compute(
            self.device_setting, self.compute_type_setting
        )
        self.resolved_device = device
        self.resolved_compute_type = compute_type

        factory = self._model_factory
        if factory is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise TranscriptionError(_import_failure_message(exc)) from exc
            factory = WhisperModel

        logger.info(
            "Loading Whisper model=%s device=%s compute_type=%s",
            self.model_size,
            device,
            compute_type,
        )
        try:
            self._model = self._build(factory, self.model_size, device, compute_type)
        except Exception as first_exc:
            if device != "cpu":
                logger.warning(
                    "Whisper load failed on %s (%s); retrying on CPU.",
                    device,
                    first_exc,
                )
                try:
                    self.resolved_device = "cpu"
                    self.resolved_compute_type = "int8"
                    self._model = self._build(
                        factory, self.model_size, "cpu", "int8"
                    )
                except Exception as cpu_exc:
                    raise TranscriptionError(
                        f"Failed to load Whisper model '{self.model_size}': {cpu_exc}"
                    ) from cpu_exc
            else:
                raise TranscriptionError(
                    f"Failed to load Whisper model '{self.model_size}': {first_exc}"
                ) from first_exc

        return self._model


_default_holder: WhisperModelHolder | None = None


def get_default_holder(
    model_size: str | None = None,
    device: str | None = None,
    compute_type: str | None = None,
) -> WhisperModelHolder:
    """Return a process-wide holder; recreate if model size changes."""
    global _default_holder
    size = model_size or config.WHISPER_MODEL
    dev = device or config.WHISPER_DEVICE
    ctype = compute_type or config.WHISPER_COMPUTE_TYPE

    if _default_holder is None:
        _default_holder = WhisperModelHolder(size, dev, ctype)
        return _default_holder

    if (
        _default_holder.model_size != size
        or _default_holder.device_setting != dev
        or _default_holder.compute_type_setting != ctype
    ):
        _default_holder = WhisperModelHolder(size, dev, ctype)

    return _default_holder


def reset_default_holder() -> None:
    global _default_holder
    if _default_holder is not None:
        _default_holder.reset()
    _default_holder = None


def transcribe_audio(
    audio_path: str | Path,
    *,
    language: str | None = None,
    model_size: str | None = None,
    device: str | None = None,
    compute_type: str | None = None,
    holder: WhisperModelHolder | None = None,
    on_progress: Callable[[], None] | None = None,
    beam_size: int | None = None,
    vad_filter: bool | None = None,
) -> list[TranscriptSegment]:
    """
    Transcribe a local audio file into timed TranscriptSegment list.

    Raises TranscriptionError for normal user/setup failures.
    """
    path = Path(audio_path).expanduser()
    if not path.exists():
        raise TranscriptionError(f"Audio file does not exist: {path}")
    if not path.is_file():
        raise TranscriptionError(f"Audio path is not a file: {path}")
    if path.stat().st_size <= 0:
        raise TranscriptionError(f"Audio file is empty: {path}")

    lang = language or config.SOURCE_LANGUAGE
    model_holder = holder or get_default_holder(model_size, device, compute_type)

    # Model load and the first decode pass emit nothing, so beat on a timer too;
    # otherwise the UI cannot tell "loading/decoding" from "hung".
    stop_beat = threading.Event()
    beat_thread: threading.Thread | None = None
    if on_progress:
        on_progress()

        def _beat_loop() -> None:
            while not stop_beat.wait(HEARTBEAT_INTERVAL_S):
                try:
                    on_progress()
                except Exception:  # noqa: BLE001
                    return

        beat_thread = threading.Thread(
            target=_beat_loop, daemon=True, name="asr-heartbeat"
        )
        beat_thread.start()

    try:
        return _transcribe_with_model(
            path=path,
            lang=lang,
            model_holder=model_holder,
            on_progress=on_progress,
            beam_size=beam_size,
            vad_filter=vad_filter,
        )
    finally:
        stop_beat.set()
        if beat_thread is not None:
            beat_thread.join(timeout=1.0)


def _transcribe_with_model(
    *,
    path: Path,
    lang: str,
    model_holder: WhisperModelHolder,
    on_progress: Callable[[], None] | None,
    beam_size: int | None,
    vad_filter: bool | None,
) -> list[TranscriptSegment]:
    try:
        model = model_holder.get_model()
    except TranscriptionError:
        raise
    except Exception as exc:
        raise TranscriptionError(f"Unable to initialize Whisper: {exc}") from exc

    beam = max(1, int(beam_size if beam_size is not None else getattr(config, "WHISPER_BEAM_SIZE", 3) or 3))
    vad = vad_filter if vad_filter is not None else bool(getattr(config, "WHISPER_VAD_FILTER", True))
    prompt = (getattr(config, "WHISPER_INITIAL_PROMPT", "") or "").strip() or None

    # faster-whisper: language "zh" = Chinese; beam search improves dialogue ASR.
    transcribe_kwargs: dict[str, Any] = {
        "language": lang,
        "vad_filter": vad,
        "beam_size": beam,
        "best_of": beam,
        "patience": 1.0,
        "condition_on_previous_text": True,
        "without_timestamps": False,
    }
    if prompt:
        transcribe_kwargs["initial_prompt"] = prompt

    if on_progress:
        on_progress()

    def _collect_segments(segments_iter) -> list[Any]:
        collected: list[Any] = []
        for seg in segments_iter:
            collected.append(seg)
            if on_progress:
                on_progress()
        return collected

    try:
        segments_iter, info = model.transcribe(
            str(path.resolve()),
            **transcribe_kwargs,
        )
        raw_segments = _collect_segments(segments_iter)
    except TranscriptionError:
        raise
    except Exception as exc:
        detail = str(exc)
        cuda_hint = any(
            token in detail.lower()
            for token in ("cublas", "cudnn", "cuda", "gpu")
        )
        if (
            cuda_hint
            and (model_holder.resolved_device or "").lower() == "cuda"
        ):
            logger.warning(
                "Whisper CUDA failed (%s); retrying transcription on CPU.",
                detail,
            )
            cpu_holder = WhisperModelHolder(
                model_size=model_holder.model_size,
                device="cpu",
                compute_type="int8",
                model_factory=model_holder._model_factory,
            )
            try:
                cpu_model = cpu_holder.get_model()
                segments_iter, info = cpu_model.transcribe(
                    str(path.resolve()),
                    **transcribe_kwargs,
                )
                raw_segments = _collect_segments(segments_iter)
                model_holder = cpu_holder
            except Exception as cpu_exc:
                raise TranscriptionError(
                    f"Whisper failed on CUDA and CPU for '{path.name}': {cpu_exc}"
                ) from cpu_exc
        else:
            raise TranscriptionError(
                f"Whisper failed while reading audio '{path.name}': {exc}"
            ) from exc

    max_no_speech = float(getattr(config, "WHISPER_MAX_NO_SPEECH_PROB", 0.6) or 0.6)
    min_logprob = float(getattr(config, "WHISPER_MIN_AVG_LOGPROB", -1.0) or -1.0)

    results: list[TranscriptSegment] = []
    for seg in raw_segments:
        text = normalize_transcript_text(getattr(seg, "text", "") or "")
        if not text:
            continue
        # Whisper's own doubt signals: high no-speech probability together with
        # a poor average logprob means it was guessing over music or silence.
        no_speech = getattr(seg, "no_speech_prob", None)
        logprob = getattr(seg, "avg_logprob", None)
        if (
            no_speech is not None
            and logprob is not None
            and float(no_speech) > max_no_speech
            and float(logprob) < min_logprob
        ):
            logger.warning(
                "Dropping low-confidence ASR cue (no_speech=%.2f logprob=%.2f): %r",
                float(no_speech),
                float(logprob),
                text[:60],
            )
            continue
        start = float(getattr(seg, "start", 0.0) or 0.0)
        end = float(getattr(seg, "end", start) or start)
        if end < start:
            end = start
        results.append(TranscriptSegment(start=start, end=end, text=text))

    detected = getattr(info, "language", None)
    logger.info(
        "Whisper info language=%s probability=%s",
        detected,
        getattr(info, "language_probability", None),
    )

    if not results:
        # Whisper ran fine and simply heard nothing worth keeping — either no
        # cues at all, or only ones it doubted. Both mean a music-only clip, and
        # callers publish the source video instead of inventing subtitles.
        # A genuinely broken audio file fails earlier, inside the model.
        logger.info(
            "No usable speech in %s (%s raw cues); treating as music-only.",
            path.name,
            len(raw_segments),
        )
        return []

    logger.info(
        "Transcribed %s segments from %s (device=%s)",
        len(results),
        path.name,
        model_holder.resolved_device,
    )
    return clamp_asr_segment_timestamps(results)
