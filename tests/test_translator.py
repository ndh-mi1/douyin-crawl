"""Unit tests for Phase 4: local translation (mocked Argos)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from core.errors import TranslationError
from core.transcriber import TranscriptSegment
from core.translator import ArgosTranslator, BaseTranslator, translate_segments


class FakeTranslator(BaseTranslator):
    def __init__(self) -> None:
        self.calls: list[str] = []

    def translate(self, text: str) -> str:
        if not text or not text.strip():
            return ""
        self.calls.append(text)
        return f"VI:{text}"


def test_glossary_mask_restore_roundtrip() -> None:
    from core.translator_glossary import mask_glossary, polish_translation, restore_glossary

    gloss = {"陆总": "Tổng Lục", "苏软软": "Tô Nhuyễn Nhuyễn"}
    masked, ph = mask_glossary("陆总,苏软软快低头", gloss)
    assert "陆总" not in masked
    assert "⟦N" in masked
    restored = restore_glossary(list(ph.keys())[0] + " hãy cúi", ph)
    assert "Tổng Lục" in restored or "Tô Nhuyễn Nhuyễn" in restored
    assert polish_translation("Su Soft Soft.", "苏软软。", gloss).startswith(
        "Tô Nhuyễn Nhuyễn"
    )
    assert "bình thường" in polish_translation(
        "Diện mạo trung bình.", "看着一般。", gloss
    ).lower()


def test_polish_collapses_repeated_punctuation() -> None:
    from core.translator_glossary import polish_translation

    out = polish_translation("Xin lỗi,, bạn.", "对不起。", {})
    assert ",," not in out
    assert ".." not in out


def test_translation_has_cjk_leak() -> None:
    from core.translator_glossary import translation_has_cjk_leak

    assert translation_has_cjk_leak("Tổng Lục 你好")
    assert not translation_has_cjk_leak("Tổng Lục.")


def test_load_glossary_merges_user_file(tmp_path, monkeypatch) -> None:
    import config
    from core.translator_glossary import load_glossary

    user = tmp_path / "glossary_user.json"
    user.write_text('{"测试": "thử nghiệm"}', encoding="utf-8")
    monkeypatch.setattr(config, "GLOSSARY_USER_FILE", user)
    gloss = load_glossary()
    assert gloss.get("测试") == "thử nghiệm"


def test_translate_segments_sends_only_the_cue_itself() -> None:
    """Plain MT engines translate whatever they are given, prompts included.

    Prefixing a cue with the previous line made Google return that previous line
    back inside the translation ("Ảnh trên: …"), so every subtitle showed the
    text of the one before it.
    """
    from core.translator import CascadeTranslator, translate_segments

    calls: list[str] = []

    class TrackFake(FakeTranslator):
        def translate(self, text: str) -> str:
            calls.append(text)
            return f"vi::{text}"

    cascade = CascadeTranslator([TrackFake()])
    segments = [
        TranscriptSegment(0.0, 1.0, "你好"),
        TranscriptSegment(1.0, 2.0, "世界"),
    ]
    out = translate_segments(segments, translator=cascade, chunk_chars=0)

    assert len(calls) >= 2
    assert all("上文" not in call for call in calls), calls
    assert "你好" not in out[1].translation, "cue 2 leaked cue 1"


def test_translate_segments_preserves_timing_and_source() -> None:
    segments = [
        TranscriptSegment(0.0, 1.0, "你好"),
        TranscriptSegment(1.0, 2.5, "世界"),
    ]
    out = translate_segments(segments, translator=FakeTranslator(), chunk_chars=0)
    assert out[0].start == 0.0
    assert out[0].end == 1.0
    assert out[0].text == "你好"
    assert out[0].translation == "VI:你好"
    assert out[1].text == "世界"
    assert out[1].translation == "VI:世界"
    # Original objects untouched
    assert segments[0].translation is None


def test_translate_segments_caches_duplicates() -> None:
    fake = FakeTranslator()
    segments = [
        TranscriptSegment(0.0, 1.0, "重复"),
        TranscriptSegment(1.0, 2.0, "其他"),
        TranscriptSegment(2.0, 3.0, "重复"),
    ]
    out = translate_segments(segments, translator=fake, chunk_chars=0)
    assert fake.calls == ["重复", "其他"]
    assert out[0].translation == out[2].translation == "VI:重复"
    assert out[1].translation == "VI:其他"


def test_translate_empty_string() -> None:
    fake = FakeTranslator()
    assert fake.translate("   ") == ""
    # Base path via ArgosTranslator with injected fn
    t = ArgosTranslator(translate_fn=lambda s: s.upper())
    assert t.translate("") == ""
    assert t.translate("  hi ") == "HI"


def test_argos_missing_package_error() -> None:
    with patch.dict("sys.modules", {"argostranslate": None}):
        import builtins

        real_import = builtins.__import__

        def guarded(name, *args, **kwargs):
            if name == "argostranslate" or name.startswith("argostranslate."):
                raise ImportError("nope")
            return real_import(name, *args, **kwargs)

        with patch("builtins.__import__", side_effect=guarded):
            with pytest.raises(TranslationError, match="not installed"):
                ArgosTranslator(source_lang="zh", target_lang="vi")


def test_argos_missing_language_pack_clear_error() -> None:
    fake_translate_mod = MagicMock()
    fake_translate_mod.get_installed_languages.return_value = []

    fake_pkg = MagicMock()
    fake_pkg.translate = fake_translate_mod

    with patch.dict(
        "sys.modules",
        {
            "argostranslate": fake_pkg,
            "argostranslate.translate": fake_translate_mod,
        },
    ):
        with pytest.raises(TranslationError, match="language package"):
            ArgosTranslator(source_lang="zh", target_lang="vi")


def test_argos_direct_pair() -> None:
    mock_fn = MagicMock(return_value="xin chao")
    from_lang = MagicMock()
    to_lang = MagicMock()
    from_lang.code = "zh"
    to_lang.code = "vi"
    from_lang.get_translation.return_value = MagicMock(translate=mock_fn)

    fake_translate_mod = MagicMock()
    fake_translate_mod.get_installed_languages.return_value = [from_lang, to_lang]
    fake_root = MagicMock()
    fake_root.translate = fake_translate_mod

    with patch.dict(
        "sys.modules",
        {
            "argostranslate": fake_root,
            "argostranslate.translate": fake_translate_mod,
        },
    ):
        translator = ArgosTranslator(source_lang="zh", target_lang="vi")
        assert translator.translate("你好") == "xin chao"
        mock_fn.assert_called_once_with("你好")


def test_argos_english_pivot() -> None:
    zh = MagicMock()
    en = MagicMock()
    vi = MagicMock()
    zh.code, en.code, vi.code = "zh", "en", "vi"

    zh_to_en = MagicMock(translate=MagicMock(return_value="hello"))
    en_to_vi = MagicMock(translate=MagicMock(return_value="xin chao"))
    zh.get_translation.side_effect = lambda other: zh_to_en if other is en else None
    en.get_translation.side_effect = lambda other: en_to_vi if other is vi else None

    # Direct zh->vi unavailable
    # When both in by_code, get_translation(zh, vi) returns None first
    def zh_get(other):
        if other is vi:
            return None
        if other is en:
            return zh_to_en
        return None

    zh.get_translation.side_effect = zh_get

    fake_translate_mod = MagicMock()
    fake_translate_mod.get_installed_languages.return_value = [zh, en, vi]
    fake_root = MagicMock()
    fake_root.translate = fake_translate_mod

    with patch.dict(
        "sys.modules",
        {
            "argostranslate": fake_root,
            "argostranslate.translate": fake_translate_mod,
        },
    ):
        translator = ArgosTranslator(source_lang="zh", target_lang="vi")
        assert translator.translate("你好") == "xin chao"
        zh_to_en.translate.assert_called_once_with("你好")
        en_to_vi.translate.assert_called_once_with("hello")


def test_translate_segments_preserves_order() -> None:
    fake = FakeTranslator()
    segments = [
        TranscriptSegment(i, i + 1, f"t{i}") for i in range(5)
    ]
    out = translate_segments(segments, translator=fake, chunk_chars=0)
    assert [s.text for s in out] == [f"t{i}" for i in range(5)]
    assert [s.translation for s in out] == [f"VI:t{i}" for i in range(5)]


def test_translate_segments_chunk_splits_when_possible() -> None:
    class ChunkAware(BaseTranslator):
        def translate(self, text: str) -> str:
            # Mirror Chinese 。 so splitter can recover cue count.
            return text.replace("你好", "xin chào").replace("世界", "thế giới")

    segments = [
        TranscriptSegment(0.0, 1.0, "你好"),
        TranscriptSegment(1.0, 2.0, "世界"),
    ]
    out = translate_segments(segments, translator=ChunkAware(), chunk_chars=48)
    assert out[0].translation == "xin chào"
    assert out[1].translation == "thế giới"
