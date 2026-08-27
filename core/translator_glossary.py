"""Optional Chinese→Vietnamese glossary applied around MT."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import config

logger = logging.getLogger(__name__)

# Tokens that survive MyMemory / Google better than __G0__.
_TOKEN_RE = re.compile(r"⟦N(\d+)⟧")


def load_glossary() -> dict[str, str]:
    """Merge default glossary with optional user file and ``TRANSLATE_GLOSSARY_JSON``."""
    glossary = dict(getattr(config, "TRANSLATE_GLOSSARY_DEFAULT", {}) or {})
    user_path = getattr(config, "GLOSSARY_USER_FILE", None)
    if user_path is not None:
        path = Path(user_path).expanduser()
        if path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    for key, value in data.items():
                        src = str(key).strip()
                        dst = str(value).strip()
                        if src and dst:
                            glossary[src] = dst
            except (OSError, json.JSONDecodeError) as exc:
                logger.warning("Ignoring invalid glossary user file %s: %s", path, exc)
    raw = (getattr(config, "TRANSLATE_GLOSSARY_JSON", "") or "").strip()
    if not raw:
        return glossary
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.warning("Ignoring invalid TRANSLATE_GLOSSARY_JSON: %s", exc)
        return glossary
    if not isinstance(data, dict):
        logger.warning("TRANSLATE_GLOSSARY_JSON must be a JSON object")
        return glossary
    for key, value in data.items():
        src = str(key).strip()
        dst = str(value).strip()
        if src and dst:
            glossary[src] = dst
    return glossary


def apply_glossary(text: str, glossary: dict[str, str] | None = None) -> str:
    """Replace known source terms (longest keys first)."""
    cleaned = text or ""
    mapping = glossary if glossary is not None else load_glossary()
    if not mapping or not cleaned:
        return cleaned
    for src in sorted(mapping.keys(), key=len, reverse=True):
        dst = mapping[src]
        if src and dst and src in cleaned:
            cleaned = cleaned.replace(src, dst)
    return cleaned


def mask_glossary(text: str, glossary: dict[str, str] | None = None) -> tuple[str, dict[str, str]]:
    """
    Replace glossary source terms with opaque tokens before MT.

    Tokens use the form ``⟦N0⟧`` so online MT engines tend to leave them intact.
    """
    cleaned = text or ""
    mapping = glossary if glossary is not None else load_glossary()
    placeholders: dict[str, str] = {}
    if not mapping or not cleaned:
        return cleaned, placeholders

    index = 0
    for src in sorted(mapping.keys(), key=len, reverse=True):
        dst = mapping[src]
        if not src or not dst or src not in cleaned:
            continue
        token = f"⟦N{index}⟧"
        index += 1
        # Surround with spaces so MT engines keep the marker intact.
        cleaned = cleaned.replace(src, f" {token} ")
        placeholders[token] = dst
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned, placeholders


def restore_glossary(text: str, placeholders: dict[str, str]) -> str:
    """Restore masked glossary tokens in translated text."""
    restored = text or ""
    if not placeholders:
        return restored
    for token, dst in placeholders.items():
        restored = restored.replace(token, dst)

    def _repl(match: re.Match[str]) -> str:
        token = f"⟦N{match.group(1)}⟧"
        return placeholders.get(token, match.group(0))

    restored = re.sub(r"⟦\s*N\s*(\d+)\s*⟧", _repl, restored)
    restored = re.sub(r"\[\s*N\s*(\d+)\s*\]", _repl, restored)
    restored = re.sub(r"\s{2,}", " ", restored).strip()
    return restored


_EN_LEAK_FIXES: tuple[tuple[str, str], ...] = (
    (r"\bdon'?t worry\b", "đừng lo"),
    (r"\bit'?s okay\b", "không sao"),
    (r"\bno problem\b", "không sao"),
    (r"\bthank you\b", "cảm ơn"),
    (r"\bi'?m sorry\b", "xin lỗi"),
    (r"\bsorry\b", "xin lỗi"),
    (r"\bcome on\b", "thôi nào"),
    (r"\blet'?s go\b", "đi thôi"),
    (r"\bof course\b", "dĩ nhiên"),
    (r"\ball right\b", "được rồi"),
    (r"\bokay\b", "được"),
    (r"\bok\b", "được"),
)


_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\uf900-\ufaff]")


def translation_has_cjk_leak(vi: str) -> bool:
    """True if Vietnamese translation still contains CJK characters."""
    return bool(_CJK_RE.search(vi or ""))


def polish_translation(vi: str, zh: str, glossary: dict[str, str] | None = None) -> str:
    """
    Post-edit Vietnamese after MT.

    Online engines often mangle mid-sentence mask tokens; for those backends we
    translate raw Chinese then force glossary names/terms here.
    """
    out = (vi or "").strip()
    source = zh or ""
    mapping = glossary if glossary is not None else load_glossary()
    if not out:
        return out

    # Replace any leaked Chinese glossary keys.
    for src, dst in sorted(mapping.items(), key=lambda item: len(item[0]), reverse=True):
        if src and src in out:
            out = out.replace(src, dst)

    # Strip broken mask leftovers from prior runs / partial engine damage.
    out = re.sub(r"[⟦⟧]\s*N?\s*\d*\s*[⟦⟧]?", " ", out)
    out = re.sub(r"⟦\s*N\s*\d+\s*⟧", " ", out)
    # Fix spaced punctuation / doubled spaces from online MT.
    out = re.sub(r"\s+([,.;:!?…])", r"\1", out)
    out = re.sub(r"([({\[])\s+", r"\1", out)
    out = re.sub(r"([,.;:!?…]){2,}", r"\1", out)
    out = re.sub(r"\s+([)}\]])", r"\1", out)
    out = re.sub(r"\s{2,}", " ", out).strip(" ,;.")

    if "苏软软" in source:
        for bad in (
            "Su Soft Soft",
            "Su Soft",
            "Soft Soft",
            "Mềm mại",
            "Nhuyễn nhuyễn",
        ):
            out = out.replace(bad, "Tô Nhuyễn Nhuyễn")
        if out in {"", ".", "!", "?"} or out.lower().startswith("su soft"):
            out = "Tô Nhuyễn Nhuyễn."
        elif "Tô Nhuyễn Nhuyễn" in out and not out.endswith((".", "!", "?")):
            out = out.rstrip(" ,;") + "."

    if "陆总" in source:
        for bad in (
            "Ông Lư",
            "Ông Lu",
            "Chủ tịch Lỗ",
            "Chủ tịch Lu",
            "Lỗ Tổng",
            "Lu Tổng",
            "Tổng thống Lỗ",
            "Land Total",
        ):
            out = out.replace(bad, "Tổng Lục")
        # Standalone vocative cues.
        if len(source.strip()) <= 4 and "Tổng Lục" not in out:
            out = "Tổng Lục!" if source.strip().endswith(("!", "！")) else "Tổng Lục."

    if "小米椒" in source:
        for bad in (
            "millet pepper",
            "Millet pepper",
            "small millet pepper",
            "hạt kê",
            "tiêu kê",
            "hạt tiêu nhỏ",
            "một hạt tiêu nhỏ",
        ):
            out = out.replace(bad, "ớt hiểm")
        out = out.replace("a small ớt hiểm", "một ít ớt hiểm")
        out = out.replace("small ớt hiểm", "ớt hiểm")
        out = out.replace("to refresh", "để tăng vị")
        out = out.replace("Me, I put", "Tôi chỉ cho")
        out = out.replace("I put a small", "tôi chỉ cho một ít")
        out = out.replace("I thought I couldn 't eat it at all", "tôi tưởng một chút sẽ không nhận ra")
        out = out.replace("I thought I couldn't eat it at all", "tôi tưởng một chút sẽ không nhận ra")
        out = re.sub(r"\bMe,\s*", "Tôi, ", out)
        out = re.sub(r"\bI\b", "tôi", out)

    if "看着一般" in source.replace(" ", ""):
        # Common MT miss for this short line.
        if "trung bình" in out.lower() or "diện mạo" in out.lower():
            out = "Trông cũng bình thường."

    if "低头" in source and ("cúi" not in out.lower() and "đầu" not in out.lower()):
        if re.search(r"\b(lower|bow|head)\b", out, re.I):
            out = "Cúi đầu đi." if source.strip().endswith(("!", "！")) else "Cúi đầu."

    # Light English-leak cleanup (common short phrases left by online MT).
    for pattern, repl in _EN_LEAK_FIXES:
        out = re.sub(pattern, repl, out, flags=re.IGNORECASE)

    out = re.sub(r"\s{2,}", " ", out).strip()
    return out
