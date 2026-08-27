"""Polish Vietnamese translations via Google Gemini API."""

from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
from typing import Any

import config
from core.errors import TranslationError
from core.transcriber import TranscriptSegment, normalize_transcript_text
from core.translator_glossary import polish_translation

logger = logging.getLogger(__name__)

_JSON_ARRAY_RE = re.compile(r"\[[\s\S]*\]")


def gemini_polish_enabled() -> bool:
    return bool(config.GEMINI_POLISH_ENABLED and (config.GEMINI_API_KEY or "").strip())


def _api_url() -> str:
    model = (config.GEMINI_MODEL or "gemini-2.0-flash").strip()
    key = (config.GEMINI_API_KEY or "").strip()
    return (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={key}"
    )


def _call_gemini(prompt: str) -> str:
    key = (config.GEMINI_API_KEY or "").strip()
    if not key:
        raise TranslationError(
            "GEMINI_API_KEY chưa cấu hình. Đặt biến môi trường GEMINI_API_KEY.",
            stage="gemini",
        )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": float(config.GEMINI_TEMPERATURE),
            "maxOutputTokens": int(config.GEMINI_MAX_OUTPUT_TOKENS),
        },
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        _api_url(),
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=float(config.GEMINI_TIMEOUT_S)) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:600]
        raise TranslationError(
            f"Gemini API HTTP {exc.code}: {detail}",
            stage="gemini",
        ) from exc
    except urllib.error.URLError as exc:
        raise TranslationError(f"Gemini API network error: {exc.reason}", stage="gemini") from exc

    try:
        body: dict[str, Any] = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise TranslationError(f"Gemini API invalid JSON: {exc}", stage="gemini") from exc

    candidates = body.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise TranslationError("Gemini API returned no candidates", stage="gemini")
    parts = candidates[0].get("content", {}).get("parts", [])
    texts: list[str] = []
    for part in parts:
        if isinstance(part, dict) and part.get("text"):
            texts.append(str(part["text"]))
    if not texts:
        raise TranslationError("Gemini API empty text", stage="gemini")
    return "\n".join(texts).strip()


def _build_prompt(pairs: list[tuple[str, str]]) -> str:
    lines = json.dumps(
        [{"zh": zh, "vi": vi} for zh, vi in pairs],
        ensure_ascii=False,
    )
    return (
        "Bạn là biên tập phụ đề/lồng tiếng Việt cho phim ngắn Trung Quốc.\n"
        "Với mỗi câu, sửa bản dịch Việt cho tự nhiên, dễ đọc khi lồng tiếng, "
        "giữ đúng nghĩa và thời lượng ngắn gọn. Không để sót chữ Trung.\n"
        "Trả về CHỈ một JSON array các chuỗi tiếng Việt, cùng số phần tử, "
        "thứ tự giữ nguyên.\n\n"
        f"Input:\n{lines}"
    )


def _parse_vi_array(text: str, expected: int) -> list[str]:
    match = _JSON_ARRAY_RE.search(text or "")
    if not match:
        raise TranslationError(
            "Gemini không trả JSON array hợp lệ",
            stage="gemini",
        )
    try:
        parsed = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise TranslationError(f"Gemini JSON parse error: {exc}", stage="gemini") from exc
    if not isinstance(parsed, list):
        raise TranslationError("Gemini JSON phải là array", stage="gemini")
    out = [normalize_transcript_text(str(x)) for x in parsed]
    if len(out) != expected:
        raise TranslationError(
            f"Gemini trả {len(out)} câu, cần {expected}",
            stage="gemini",
        )
    return out


def polish_segments_gemini(
    segments: list[TranscriptSegment],
    *,
    chunk_size: int | None = None,
) -> list[TranscriptSegment]:
    """Rewrite ``translation`` fields using Gemini; preserves timing + source text."""
    if not segments:
        return segments
    if not gemini_polish_enabled():
        return segments

    size = max(1, int(chunk_size or config.GEMINI_CHUNK_LINES))
    out: list[TranscriptSegment] = []

    for start in range(0, len(segments), size):
        chunk = segments[start : start + size]
        pairs = [
            (seg.text, seg.translation or seg.text or "")
            for seg in chunk
        ]
        prompt = _build_prompt(pairs)
        logger.info("Gemini polish chunk %d (%d lines)", start // size + 1, len(chunk))
        response = _call_gemini(prompt)
        vi_lines = _parse_vi_array(response, len(chunk))
        for seg, vi in zip(chunk, vi_lines, strict=True):
            polished = polish_translation(vi, seg.text)
            out.append(
                TranscriptSegment(
                    start=seg.start,
                    end=seg.end,
                    text=seg.text,
                    translation=polished or vi,
                )
            )
    return out
