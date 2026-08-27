"""Chinese → Vietnamese translation (online MyMemory/Google + offline Argos)."""

from __future__ import annotations

import logging
import re
import time
from abc import ABC, abstractmethod
from typing import Callable

import config
from core.errors import TranslationError
from core.transcriber import TranscriptSegment, normalize_transcript_text
from core.translator_glossary import (
    load_glossary,
    mask_glossary,
    polish_translation,
    restore_glossary,
)

logger = logging.getLogger(__name__)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…。！？])\s*")


class BaseTranslator(ABC):
    """Minimal translator interface."""

    @abstractmethod
    def translate(self, text: str) -> str:
        """Translate a single string. Empty input returns empty output."""


class ArgosTranslator(BaseTranslator):
    """
    Offline Argos Translate backend.

    Does not call any online translation API. If the language package is
    missing, raises TranslationError with setup instructions.
    """

    def __init__(
        self,
        source_lang: str | None = None,
        target_lang: str | None = None,
        *,
        translate_fn: Callable[[str], str] | None = None,
    ) -> None:
        self.source_lang = (source_lang or config.SOURCE_LANGUAGE).strip().lower()
        self.target_lang = (target_lang or config.TARGET_LANGUAGE).strip().lower()
        self._translate_fn = translate_fn
        self._ready = translate_fn is not None

        if not self._ready:
            self._translate_fn = self._build_argos_translate_fn(
                self.source_lang, self.target_lang
            )
            self._ready = True

    @staticmethod
    def _build_argos_translate_fn(
        source_lang: str, target_lang: str
    ) -> Callable[[str], str]:
        try:
            from argostranslate import translate as argos_translate
        except ImportError as exc:
            raise TranslationError(
                "argostranslate is not installed. "
                "Install with: pip install argostranslate"
            ) from exc

        try:
            installed = list(argos_translate.get_installed_languages())
        except Exception as exc:
            raise TranslationError(
                f"Unable to list Argos language packages: {exc}"
            ) from exc

        by_code = {lang.code: lang for lang in installed}

        if source_lang in by_code and target_lang in by_code:
            from_lang = by_code[source_lang]
            to_lang = by_code[target_lang]
            direct = from_lang.get_translation(to_lang)
            if direct is not None:
                logger.info(
                    "Argos translator ready: %s -> %s (direct)",
                    source_lang,
                    target_lang,
                )
                return direct.translate

        if (
            source_lang in by_code
            and target_lang in by_code
            and "en" in by_code
            and source_lang != "en"
            and target_lang != "en"
        ):
            from_lang = by_code[source_lang]
            en_lang = by_code["en"]
            to_lang = by_code[target_lang]
            first = from_lang.get_translation(en_lang)
            second = en_lang.get_translation(to_lang)
            if first is not None and second is not None:

                def pivot_translate(text: str) -> str:
                    mid = first.translate(text)
                    return second.translate(mid)

                logger.info(
                    "Argos translator ready: %s -> en -> %s (pivot)",
                    source_lang,
                    target_lang,
                )
                return pivot_translate

        installed_codes = sorted({lang.code for lang in installed}) or ["(none)"]
        raise TranslationError(
            f"Argos language package for {source_lang} -> {target_lang} "
            "is not installed (and no en pivot available). "
            "Install offline packages, for example:\n"
            "  python -c \"import argostranslate.package as p; "
            "p.update_package_index(); "
            "pkgs=p.get_available_packages(); "
            f"want=[x for x in pkgs if x.from_code=='{source_lang}' "
            f"and x.to_code=='{target_lang}']; "
            "print(want); "
            "[x.install() for x in want]\"\n"
            "If there is no direct pair, install both "
            f"'{source_lang}->en' and 'en->{target_lang}'. "
            f"Currently installed language codes: {', '.join(installed_codes)}"
        )

    def translate(self, text: str) -> str:
        if text is None:
            return ""
        stripped = text.strip()
        if not stripped:
            return ""
        assert self._translate_fn is not None
        try:
            out = self._translate_fn(stripped)
        except TranslationError:
            raise
        except Exception as exc:
            raise TranslationError(
                f"Argos failed to translate text: {exc}"
            ) from exc
        return (out or "").strip()


class OnlineTranslator(BaseTranslator):
    """
    Free online MT via deep-translator (MyMemory / Google).

    No API key. Requires network. Raises TranslationError on failure.
    """

    def __init__(
        self,
        source_lang: str | None = None,
        target_lang: str | None = None,
        *,
        provider: str = "mymemory",
        translate_fn: Callable[[str], str] | None = None,
        retries: int = 2,
        pause_s: float = 0.15,
    ) -> None:
        self.source_lang = (source_lang or config.SOURCE_LANGUAGE).strip().lower()
        self.target_lang = (target_lang or config.TARGET_LANGUAGE).strip().lower()
        self.provider = (provider or "mymemory").strip().lower()
        self._retries = max(0, int(retries))
        self._pause_s = max(0.0, float(pause_s))
        if translate_fn is not None:
            self._translate_fn = translate_fn
        else:
            self._translate_fn = self._build_online_fn(self.provider)

    def _map_codes(self, provider: str) -> tuple[str, str]:
        src = self.source_lang
        tgt = self.target_lang
        if provider in {"google", "gt"}:
            # Google prefers zh-CN for Simplified Chinese.
            if src in {"zh", "zh-cn", "zh_cn", "chinese"}:
                src = "zh-CN"
            return src, tgt
        # MyMemory often wants zh-CN / vi-VN.
        if src in {"zh", "zh-cn", "zh_cn", "chinese"}:
            src = "zh-CN"
        if tgt in {"vi", "vie", "vietnamese"}:
            tgt = "vi-VN"
        return src, tgt

    def _build_online_fn(self, provider: str) -> Callable[[str], str]:
        try:
            from deep_translator import GoogleTranslator, MyMemoryTranslator
        except ImportError as exc:
            raise TranslationError(
                "deep-translator is not installed. "
                "Install with: pip install deep-translator"
            ) from exc

        src, tgt = self._map_codes(provider)
        if provider in {"google", "gt"}:
            engine = GoogleTranslator(source=src, target=tgt)

            def translate(text: str) -> str:
                return engine.translate(text)

            logger.info("Online translator ready: google %s -> %s", src, tgt)
            return translate

        if provider in {"mymemory", "my_memory", "memory"}:
            engine = MyMemoryTranslator(source=src, target=tgt)

            def translate(text: str) -> str:
                return engine.translate(text)

            logger.info("Online translator ready: mymemory %s -> %s", src, tgt)
            return translate

        raise TranslationError(
            f"Unknown online translation provider: {provider!r} "
            "(use mymemory or google)"
        )

    def translate(self, text: str) -> str:
        if text is None:
            return ""
        stripped = text.strip()
        if not stripped:
            return ""
        last_exc: Exception | None = None
        for attempt in range(self._retries + 1):
            try:
                out = self._translate_fn(stripped)
                if self._pause_s:
                    time.sleep(self._pause_s)
                return (out or "").strip()
            except TranslationError:
                raise
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                logger.warning(
                    "Online MT attempt %s failed (%s): %s",
                    attempt + 1,
                    self.provider,
                    exc,
                )
                time.sleep(0.4 * (attempt + 1))
        raise TranslationError(
            f"Online MT ({self.provider}) failed after retries: {last_exc}"
        ) from last_exc


class CascadeTranslator(BaseTranslator):
    """Try multiple translators in order until one succeeds."""

    def __init__(self, backends: list[BaseTranslator]) -> None:
        if not backends:
            raise TranslationError("CascadeTranslator requires at least one backend")
        self.backends = list(backends)

    def translate(self, text: str) -> str:
        if text is None:
            return ""
        stripped = text.strip()
        if not stripped:
            return ""
        last_exc: Exception | None = None
        for engine in self.backends:
            try:
                return engine.translate(stripped)
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                logger.warning(
                    "Cascade MT backend %s failed (%s); trying next.",
                    type(engine).__name__,
                    exc,
                )
        raise TranslationError(
            f"All cascade MT backends failed: {last_exc}"
        ) from last_exc


def resolve_translator(
    source_lang: str | None = None,
    target_lang: str | None = None,
) -> BaseTranslator:
    """
    Build the configured translator.

    ``TRANSLATE_BACKEND``:
    - ``mymemory`` / ``google``: online only (google still falls back to mymemory)
    - ``argos``: offline only
    - ``auto`` (default): try google → mymemory → argos (per cue via cascade)
    """
    backend = (getattr(config, "TRANSLATE_BACKEND", "auto") or "auto").strip().lower()
    if backend in {"argos", "offline"}:
        return ArgosTranslator(source_lang, target_lang)

    preferred: list[str]
    if backend in {"mymemory", "my_memory", "memory"}:
        preferred = ["mymemory"]
    elif backend in {"google", "gt"}:
        preferred = ["google", "mymemory"]
    else:
        # auto / unknown → Google first (usually better), then MyMemory.
        preferred = ["google", "mymemory"]

    online_backends: list[BaseTranslator] = []
    for provider in preferred:
        try:
            online = OnlineTranslator(
                source_lang, target_lang, provider=provider
            )
            # Probe with a short phrase so we skip dead providers early.
            online.translate("你好")
            online_backends.append(online)
            logger.info("MT provider available: %s", provider)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Online provider %s unavailable (%s); skipping.",
                provider,
                exc,
            )

    if len(online_backends) == 1:
        return online_backends[0]
    if len(online_backends) > 1:
        return CascadeTranslator(online_backends)

    logger.warning("All online MT providers failed; falling back to Argos.")
    return ArgosTranslator(source_lang, target_lang)


def _split_translated_chunk(text: str, expected: int) -> list[str] | None:
    """Split a chunk translation into ``expected`` parts when punctuation aligns."""
    cleaned = (text or "").strip()
    if expected <= 1:
        return [cleaned] if cleaned else None
    parts = [p.strip() for p in _SENTENCE_SPLIT_RE.split(cleaned) if p.strip()]
    if len(parts) == expected:
        return [p.rstrip("。.") for p in parts]
    soft = [p.strip() for p in re.split(r"(?<=[,;，；])\s*", cleaned) if p.strip()]
    if len(soft) == expected:
        return [p.rstrip("，,;；。.") for p in soft]
    return None


def _chunk_indices(segments: list[TranscriptSegment], max_chars: int) -> list[list[int]]:
    """Group segment indices into translation chunks (keeps timing per segment)."""
    if max_chars <= 0:
        return [[i] for i in range(len(segments))]

    batches: list[list[int]] = []
    current: list[int] = []
    chars = 0
    for index, seg in enumerate(segments):
        text = normalize_transcript_text(seg.text)
        length = len(text)
        if current and chars + length > max_chars:
            batches.append(current)
            current = []
            chars = 0
        current.append(index)
        chars += length
    if current:
        batches.append(current)
    return batches


def translate_segments(
    segments: list[TranscriptSegment],
    *,
    translator: BaseTranslator | None = None,
    source_lang: str | None = None,
    target_lang: str | None = None,
    chunk_chars: int | None = None,
) -> list[TranscriptSegment]:
    """
    Translate segments while preserving order, start, end, and source ``text``.

    Default online MT translates per cue (``TRANSLATE_CHUNK_CHARS=0``) to avoid
    mis-aligned splits. Glossary names/terms are masked with ``⟦Nn⟧`` tokens.
    """
    if not segments:
        return []

    engine = translator or resolve_translator(source_lang, target_lang)
    limit = (
        config.TRANSLATE_CHUNK_CHARS if chunk_chars is None else int(chunk_chars)
    )
    glossary = load_glossary()
    # Online MT mangles mid-sentence mask tokens; translate raw ZH then polish.
    use_mask = not isinstance(engine, (OnlineTranslator, CascadeTranslator))
    cache: dict[str, str] = {}
    translations: list[str | None] = [None] * len(segments)

    def prepare(source: str) -> tuple[str, dict[str, str]]:
        normalized = normalize_transcript_text(source)
        if use_mask:
            return mask_glossary(normalized, glossary)
        return normalized, {}

    def cached_translate(source: str, placeholders: dict[str, str], zh_raw: str) -> str:
        cache_key = source
        if cache_key not in cache:
            raw = engine.translate(source)
            restored = restore_glossary(raw, placeholders) if placeholders else raw
            cache[cache_key] = polish_translation(restored, zh_raw, glossary)
        return cache[cache_key]

    def with_prev_context(index: int, text: str) -> str:
        """One-line prior cue for online MT (per-cue mode only)."""
        if limit > 0 or index <= 0:
            return text
        if not isinstance(engine, (OnlineTranslator, CascadeTranslator)):
            return text
        prev_vi = translations[index - 1]
        prev_zh = normalize_transcript_text(segments[index - 1].text)
        if not prev_vi or not prev_zh:
            return text
        ctx = f"上文：{prev_zh[:40]}（{prev_vi[:56]}）"
        return f"{ctx}\n{text}"

    for batch in _chunk_indices(segments, limit):
        prepared = [
            (i, *prepare(segments[i].text), segments[i].text) for i in batch
        ]
        pairs = [
            (i, text, ph, zh)
            for i, text, ph, zh in prepared
            if text
        ]
        for i in batch:
            if not normalize_transcript_text(segments[i].text):
                translations[i] = ""
        if not pairs:
            continue

        if len(pairs) == 1:
            only_i, only_text, only_ph, only_zh = pairs[0]
            ctx_text = with_prev_context(only_i, only_text)
            translations[only_i] = cached_translate(ctx_text, only_ph, only_zh)
            continue

        indices = [i for i, _, _, _ in pairs]
        pieces = [text for _, text, _, _ in pairs]
        zh_parts = [zh for _, _, _, zh in pairs]
        merged_ph: dict[str, str] = {}
        for _, _, ph, _ in pairs:
            merged_ph.update(ph)
        joined = "。".join(p.rstrip("。.!！？?") for p in pieces)
        joined_zh = "。".join(normalize_transcript_text(z) for z in zh_parts)
        chunk_out = cached_translate(joined, merged_ph, joined_zh)
        split = _split_translated_chunk(chunk_out, len(pairs))
        if split is None:
            logger.debug(
                "Chunk split mismatch for %s cues; per-segment fallback",
                len(pairs),
            )
            for i, piece, ph, zh in pairs:
                ctx_piece = with_prev_context(i, piece)
                translations[i] = cached_translate(ctx_piece, ph, zh)
        else:
            for (i, _piece, _ph, zh), part in zip(pairs, split, strict=True):
                translations[i] = polish_translation(part, zh, glossary)

    output = [
        TranscriptSegment(
            start=seg.start,
            end=seg.end,
            text=seg.text,
            translation=translations[index] or "",
        )
        for index, seg in enumerate(segments)
    ]

    logger.info(
        "Translated %s segments (%s unique strings cached, chunk_chars=%s, backend=%s)",
        len(output),
        len(cache),
        limit,
        type(engine).__name__,
    )
    return output
