"""Polish Vietnamese translations via Google Gemini API."""

from __future__ import annotations

import json
import logging
import re
import time
import urllib.error
import urllib.request
from typing import Any

import config
from core.errors import TranslationError
from core.transcriber import TranscriptSegment, normalize_transcript_text
from core.translator_glossary import polish_translation

logger = logging.getLogger(__name__)

_JSON_ARRAY_RE = re.compile(r"\[[\s\S]*\]")
_RETRY_DELAY_RE = re.compile(
    r'(?:"retryDelay"\s*:\s*"|retry in )(\d+(?:\.\d+)?)s', re.IGNORECASE
)


class GeminiHTTPError(TranslationError):
    """An HTTP error from Gemini, keeping the status code for retry decisions."""

    def __init__(self, code: int, detail: str) -> None:
        super().__init__(f"Gemini API HTTP {code}: {detail}", stage="gemini")
        self.code = code
        self.detail = detail

    @property
    def is_rate_limit(self) -> bool:
        return self.code == 429

    @property
    def retry_after_s(self) -> float:
        """Server-suggested wait, capped so a job cannot stall for minutes."""
        match = _RETRY_DELAY_RE.search(self.detail)
        suggested = float(match.group(1)) if match else float(config.GEMINI_RETRY_WAIT_S)
        return max(1.0, min(float(config.GEMINI_RETRY_WAIT_MAX_S), suggested))


import contextvars

_active_gemini_key: contextvars.ContextVar[str] = contextvars.ContextVar("_active_gemini_key", default="")


def gemini_polish_enabled(api_key: str = "") -> bool:
    effective_key = (api_key or "").strip() or _active_gemini_key.get() or (config.GEMINI_API_KEY or "").strip()
    return bool(config.GEMINI_POLISH_ENABLED and effective_key)


def _api_url(model: str = "", api_key: str = "") -> str:
    model = (model or config.GEMINI_MODEL or "gemini-3.6-flash").strip()
    key = (api_key or "").strip() or _active_gemini_key.get() or (config.GEMINI_API_KEY or "").strip()
    return (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={key}"
    )


def _fallback_model() -> str:
    """A second model to lean on once the primary one's daily quota is gone."""
    alt = (config.GEMINI_MODEL_FALLBACK or "").strip()
    return "" if alt == (config.GEMINI_MODEL or "").strip() else alt


def _post_gemini(payload: dict[str, Any], model: str = "") -> dict[str, Any]:
    req = urllib.request.Request(
        _api_url(model),
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=float(config.GEMINI_TIMEOUT_S)) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:600]
        raise GeminiHTTPError(exc.code, detail) from exc
    except urllib.error.URLError as exc:
        raise TranslationError(f"Gemini API network error: {exc.reason}", stage="gemini") from exc

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise TranslationError(f"Gemini API invalid JSON: {exc}", stage="gemini") from exc


def validate_gemini_api_key(api_key: str, model: str = "") -> tuple[bool, str]:
    """Check whether a Gemini API key is valid and has active quota."""
    key = (api_key or "").strip()
    if not key:
        return False, "Khóa API không được để trống."
    target_model = (model or config.GEMINI_MODEL or "gemini-2.5-flash").strip()
    payload = {
        "contents": [{"parts": [{"text": "Xin chào, phản hồi ngắn gọn: OK"}]}],
        "generationConfig": {"maxOutputTokens": 10},
    }
    tok = _active_gemini_key.set(key)
    try:
        data = _post_gemini(payload, model=target_model)
        candidates = data.get("candidates") or []
        if not candidates:
            return False, "Gemini không trả về kết quả hợp lệ."
        return True, f"Khóa API hợp lệ! Kết nối thành công tới model {target_model}."
    except GeminiHTTPError as exc:
        if exc.code == 400:
            return False, f"Khóa API không đúng định dạng hoặc model không hỗ trợ (HTTP 400): {exc.detail[:160]}"
        if exc.code == 403:
            return False, f"Khóa API không hợp lệ hoặc bị vô hiệu hóa (HTTP 403): {exc.detail[:160]}"
        if exc.code == 429:
            return False, f"Khóa API đã hết hạn mức (Quota / Rate limit 429): {exc.detail[:160]}"
        return False, f"Lỗi HTTP {exc.code}: {exc.detail[:160]}"
    except Exception as exc:
        return False, f"Không thể kết nối đến Gemini: {exc}"
    finally:
        _active_gemini_key.reset(tok)


def _call_openai_compatible(
    endpoint: str,
    api_key: str,
    model: str,
    prompt: str,
    timeout_s: float = 35.0,
) -> str:
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(
            {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": float(config.GEMINI_TEMPERATURE),
            }
        ).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        raise TranslationError(f"LLM API error ({model}): {exc}", stage="gemini") from exc

    choices = body.get("choices") or []
    if not choices:
        raise TranslationError(f"LLM API ({model}) returned no choices", stage="gemini")
    content = choices[0].get("message", {}).get("content", "")
    if not content:
        raise TranslationError(f"LLM API ({model}) returned empty text", stage="gemini")
    return str(content).strip()


def _call_gemini(prompt: str, api_key: str = "", model: str = "") -> str:
    key = (api_key or "").strip() or (config.GEMINI_API_KEY or "").strip()
    if not key:
        # If no Gemini key, check if Groq or OpenRouter are available
        if config.GROQ_API_KEY:
            logger.info("No Gemini key; using Groq %s", config.GROQ_MODEL)
            return _call_openai_compatible(
                "https://api.groq.com/openai/v1/chat/completions",
                config.GROQ_API_KEY,
                config.GROQ_MODEL,
                prompt,
            )
        if config.OPENROUTER_API_KEY:
            logger.info("No Gemini key; using OpenRouter %s", config.OPENROUTER_MODEL)
            return _call_openai_compatible(
                "https://openrouter.ai/api/v1/chat/completions",
                config.OPENROUTER_API_KEY,
                config.OPENROUTER_MODEL,
                prompt,
            )
        raise TranslationError(
            "GEMINI_API_KEY chưa cấu hình. Đặt biến môi trường GEMINI_API_KEY hoặc nhập khóa API của bạn.",
            stage="gemini",
        )
    generation: dict[str, Any] = {
        "temperature": float(config.GEMINI_TEMPERATURE),
        "maxOutputTokens": int(config.GEMINI_MAX_OUTPUT_TOKENS),
    }
    level = (config.GEMINI_THINKING_LEVEL or "").strip().lower()
    if level:
        generation["thinkingConfig"] = {"thinkingLevel": level}

    payload = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": generation}
    body = None
    tok = _active_gemini_key.set(key)
    try:
        try:
            body = _post_gemini(payload, model=model) if model else _post_gemini(payload)
        except GeminiHTTPError as exc:
            if "thinkingConfig" in generation and exc.code == 400:
                logger.info("Gemini rejected thinkingLevel=%s; retrying without it.", level)
                generation.pop("thinkingConfig")
                try:
                    body = _post_gemini(payload, model=model) if model else _post_gemini(payload)
                except Exception:
                    body = None
            elif exc.is_rate_limit and _fallback_model():
                fallback = _fallback_model()
                logger.warning(
                    "Gemini %s hết hạn mức; chuyển sang %s.",
                    model or config.GEMINI_MODEL,
                    fallback,
                )
                try:
                    body = _post_gemini(payload, fallback)
                except Exception as fb_exc:
                    logger.warning("Gemini fallback %s failed: %s", fallback, fb_exc)
                    body = None
    finally:
        _active_gemini_key.reset(tok)

    if body is None:
        # Fallback 2: Groq
        if config.GROQ_API_KEY:
            try:
                logger.info("Falling back to Groq %s", config.GROQ_MODEL)
                return _call_openai_compatible(
                    "https://api.groq.com/openai/v1/chat/completions",
                    config.GROQ_API_KEY,
                    config.GROQ_MODEL,
                    prompt,
                )
            except Exception as groq_exc:
                logger.warning("Groq fallback failed: %s", groq_exc)

        # Fallback 3: OpenRouter
        if config.OPENROUTER_API_KEY:
            try:
                logger.info("Falling back to OpenRouter %s", config.OPENROUTER_MODEL)
                return _call_openai_compatible(
                    "https://openrouter.ai/api/v1/chat/completions",
                    config.OPENROUTER_API_KEY,
                    config.OPENROUTER_MODEL,
                    prompt,
                )
            except Exception as openrouter_exc:
                logger.warning("OpenRouter fallback failed: %s", openrouter_exc)

        raise exc


    candidates = body.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise TranslationError("Gemini API returned no candidates", stage="gemini")
    finish = str(candidates[0].get("finishReason") or "")
    parts = candidates[0].get("content", {}).get("parts", [])
    texts: list[str] = []
    for part in parts:
        if isinstance(part, dict) and part.get("text"):
            texts.append(str(part["text"]))
    if not texts:
        usage = body.get("usageMetadata") or {}
        raise TranslationError(
            f"Gemini API empty text (finishReason={finish or 'unknown'}, "
            f"thoughtTokens={usage.get('thoughtsTokenCount')})",
            stage="gemini",
        )
    if finish and finish != "STOP":
        raise TranslationError(
            f"Gemini trả lời dở dang (finishReason={finish})", stage="gemini"
        )
    return "\n".join(texts).strip()


def budget_chars(duration: float) -> int:
    """
    Longest Vietnamese line that still fits a cue when spoken.

    Edge neural voices read roughly ``TTS_VI_CHARS_PER_SEC`` characters per
    second. A translation longer than this budget cannot be squeezed into its
    slot without chipmunk speed-up, so the dub drifts later and later behind
    the original speech.
    """
    per_sec = float(getattr(config, "TTS_VI_CHARS_PER_SEC", 15.0) or 15.0)
    return max(12, int(max(0.0, float(duration)) * per_sec))


def _build_prompt(items: list[tuple[str, str, float]]) -> str:
    lines = json.dumps(
        [
            {
                "zh": zh,
                "vi": vi,
                "giay": round(float(dur), 2),
                "toi_da_ky_tu": budget_chars(dur),
            }
            for zh, vi, dur in items
        ],
        ensure_ascii=False,
    )
    return (
        "Bạn là biên tập phụ đề/lồng tiếng Việt cho phim ngắn Trung Quốc.\n"
        "Với mỗi câu, sửa bản dịch Việt cho tự nhiên, dễ đọc khi lồng tiếng, "
        "giữ đúng nghĩa. Không để sót chữ Trung.\n"
        "QUAN TRỌNG: mỗi câu phải đọc vừa trong «giay» giây, nên độ dài KHÔNG "
        "vượt «toi_da_ky_tu» ký tự. Nếu bản dịch dài hơn, hãy rút gọn: bỏ từ "
        "đệm, bỏ chủ ngữ thừa, dùng từ ngắn hơn — giữ ý chính, đừng bịa thêm.\n"
        "Trả về CHỈ một JSON array các chuỗi tiếng Việt, cùng số phần tử, "
        "thứ tự giữ nguyên.\n\n"
        f"Input:\n{lines}"
    )


def _salvage_string_array(block: str, expected: int) -> list[str] | None:
    """
    Rescue a nearly-valid array of strings.

    Gemini occasionally quotes a phrase inside a line ("xe Lữ Công") without
    escaping it, which breaks strict JSON even though every element still sits
    on its own line. Take each line's outermost quotes and keep the middle.
    """
    items: list[str] = []
    for line in block.splitlines():
        stripped = line.strip().rstrip(",").strip()
        if len(stripped) < 2 or not stripped.startswith('"') or not stripped.endswith('"'):
            continue
        items.append(stripped[1:-1].replace('\\"', '"').replace("\\n", " ").strip())
    return items if len(items) == expected else None


def _parse_vi_array(text: str, expected: int) -> list[str]:
    match = _JSON_ARRAY_RE.search(text or "")
    if not match:
        raise TranslationError(
            "Gemini không trả JSON array hợp lệ",
            stage="gemini",
        )
    block = match.group(0)
    try:
        parsed: Any = json.loads(block)
    except json.JSONDecodeError as exc:
        parsed = _salvage_string_array(block, expected)
        if parsed is None:
            raise TranslationError(
                f"Gemini JSON parse error: {exc}", stage="gemini"
            ) from exc
        logger.info("Recovered %d Gemini lines from malformed JSON.", len(parsed))
    if not isinstance(parsed, list):
        raise TranslationError("Gemini JSON phải là array", stage="gemini")
    out = [normalize_transcript_text(str(x)) for x in parsed]
    if len(out) != expected:
        raise TranslationError(
            f"Gemini trả {len(out)} câu, cần {expected}",
            stage="gemini",
        )
    return out


def _polish_chunk(prompt: str, expected: int, api_key: str = "", model: str = "") -> list[str]:
    """
    Ask Gemini once, retry once on a malformed answer.

    A truncated or chatty reply is usually a one-off, and losing the whole
    polish pass over it means shipping raw machine translation.
    """
    attempts = max(1, int(config.GEMINI_RETRIES))
    last: TranslationError | None = None
    for attempt in range(1, attempts + 1):
        try:
            if model:
                gemini_res = _call_gemini(prompt, api_key=api_key, model=model) if api_key else _call_gemini(prompt, model=model)
            else:
                gemini_res = _call_gemini(prompt, api_key=api_key) if api_key else _call_gemini(prompt)
            return _parse_vi_array(gemini_res, expected)
        except TranslationError as exc:
            last = exc
            if attempt >= attempts:
                break
            # Free-tier quota is per minute: waiting is the only thing that helps.
            wait = exc.retry_after_s if isinstance(exc, GeminiHTTPError) and exc.is_rate_limit else 0.0
            logger.warning(
                "Gemini polish attempt %d failed (%s); retrying%s.",
                attempt,
                str(exc)[:160],
                f" sau {wait:.0f}s" if wait else "",
            )
            if wait:
                time.sleep(wait)
    raise last  # type: ignore[misc]


def polish_segments_gemini(
    segments: list[TranscriptSegment],
    *,
    chunk_size: int | None = None,
    api_key: str = "",
    model: str = "",
) -> list[TranscriptSegment]:
    """Rewrite ``translation`` fields using Gemini; preserves timing + source text."""
    if not segments:
        return segments
    if not gemini_polish_enabled(api_key):
        return segments

    size = max(1, int(chunk_size or config.GEMINI_CHUNK_LINES))
    out: list[TranscriptSegment] = []

    for start in range(0, len(segments), size):
        chunk = segments[start : start + size]
        pairs = [
            (
                seg.text,
                seg.translation or seg.text or "",
                max(0.0, float(seg.end) - float(seg.start)),
            )
            for seg in chunk
        ]
        prompt = _build_prompt(pairs)
        logger.info("Gemini polish chunk %d (%d lines)", start // size + 1, len(chunk))
        vi_lines = _polish_chunk(prompt, len(chunk), api_key=api_key, model=model)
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
