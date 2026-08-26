"""Local speech-to-text via faster-whisper (Chinese ASR with timestamps)."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

import config
from core.errors import TranscriptionError

logger = logging.getLogger(__name__)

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


def segments_to_json(segments: list[TranscriptSegment], path: str | Path) -> Path:
    """Serialize segments to UTF-8 JSON (list of objects)."""
    destination = Path(path).expanduser()
    if destination.exists():
        raise TranscriptionError(
            f"Refusing to overwrite existing file: {destination.resolve()}"
        )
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
                raise TranscriptionError(
                    "faster-whisper could not be imported "
                    "(package missing or a native dependency failed to load). "
                    "Install with: pip install faster-whisper. "
                    "On Windows, prefer Python 3.11/3.12 if PyAV/DLL load fails. "
                    f"Detail: {exc}"
                ) from exc
            factory = WhisperModel

        logger.info(
            "Loading Whisper model=%s device=%s compute_type=%s",
            self.model_size,
            device,
            compute_type,
        )
        try:
            self._model = factory(
                self.model_size,
                device=device,
                compute_type=compute_type,
            )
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
                    self._model = factory(
                        self.model_size,
                        device="cpu",
                        compute_type="int8",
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

    try:
        model = model_holder.get_model()
    except TranscriptionError:
        raise
    except Exception as exc:
        raise TranscriptionError(f"Unable to initialize Whisper: {exc}") from exc

    beam = max(1, int(getattr(config, "WHISPER_BEAM_SIZE", 5) or 5))
    vad = bool(getattr(config, "WHISPER_VAD_FILTER", True))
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

    try:
        segments_iter, info = model.transcribe(
            str(path.resolve()),
            **transcribe_kwargs,
        )
        raw_segments = list(segments_iter)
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
                raw_segments = list(segments_iter)
                model_holder = cpu_holder
            except Exception as cpu_exc:
                raise TranscriptionError(
                    f"Whisper failed on CUDA and CPU for '{path.name}': {cpu_exc}"
                ) from cpu_exc
        else:
            raise TranscriptionError(
                f"Whisper failed while reading audio '{path.name}': {exc}"
            ) from exc

    results: list[TranscriptSegment] = []
    for seg in raw_segments:
        text = normalize_transcript_text(getattr(seg, "text", "") or "")
        if not text:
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
        raise TranscriptionError(
            "Transcription produced no speech segments "
            "(empty transcript). Check that the audio contains speech."
        )

    logger.info(
        "Transcribed %s segments from %s (device=%s)",
        len(results),
        path.name,
        model_holder.resolved_device,
    )
    return results
