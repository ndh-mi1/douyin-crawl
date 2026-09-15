"""Tests for Gemini translation polish."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from core.transcriber import TranscriptSegment
from core.translator_gemini import polish_segments_gemini


def test_polish_prompt_gives_gemini_a_length_budget_per_cue() -> None:
    """Over-long lines cannot be spoken in their slot, so the dub falls behind."""
    from core.translator_gemini import budget_chars

    segments = [TranscriptSegment(0.0, 2.0, "你好", translation="xin chao")]
    captured: dict[str, str] = {}

    def fake_call(prompt: str) -> str:
        captured["prompt"] = prompt
        return json.dumps(["Xin chào"])

    with patch("core.translator_gemini._call_gemini", side_effect=fake_call):
        with patch("core.translator_gemini.gemini_polish_enabled", return_value=True):
            polish_segments_gemini(segments)

    prompt = captured["prompt"]
    assert '"giay": 2.0' in prompt
    assert f'"toi_da_ky_tu": {budget_chars(2.0)}' in prompt
    assert "rút gọn" in prompt
    assert budget_chars(2.0) == 30
    # A cue near zero length still gets a usable floor instead of 0 characters.
    assert budget_chars(0.0) >= 12


def test_unescaped_quotes_do_not_throw_away_the_whole_chunk() -> None:
    """Gemini quotes phrases inside lines; strict JSON chokes, the text is fine."""
    from core.translator_gemini import _parse_vi_array

    reply = '[\n  "Đây là "sát khí" công thành",\n  "Câu thứ hai"\n]'
    assert _parse_vi_array(reply, 2) == ['Đây là "sát khí" công thành', "Câu thứ hai"]


def test_a_bad_reply_is_retried_before_giving_up() -> None:
    """Losing the polish pass over one malformed answer means shipping raw MT."""
    segments = [TranscriptSegment(0.0, 1.0, "你好", translation="xin chao")]
    replies = ["xin lỗi, tôi không thể", json.dumps(["Xin chào"])]

    with patch("core.translator_gemini._call_gemini", side_effect=replies) as call:
        with patch("core.translator_gemini.gemini_polish_enabled", return_value=True):
            out = polish_segments_gemini(segments)

    assert call.call_count == 2
    assert out[0].translation == "Xin chào"


def test_quota_exhaustion_falls_back_to_the_lighter_model() -> None:
    """gemini-3.6-flash allows ~20 requests/day; one channel run can spend it."""
    import config
    from core.translator_gemini import GeminiHTTPError, _call_gemini

    seen: list[str] = []

    def fake_post(payload: dict, model: str = "") -> dict:
        seen.append(model or config.GEMINI_MODEL)
        if len(seen) == 1:
            raise GeminiHTTPError(429, '{"error":{"status":"RESOURCE_EXHAUSTED"}}')
        return {
            "candidates": [
                {"finishReason": "STOP", "content": {"parts": [{"text": "[]"}]}}
            ]
        }

    with patch("core.translator_gemini._post_gemini", side_effect=fake_post):
        with patch.object(config, "GEMINI_API_KEY", "test-key"):
            assert _call_gemini("hi") == "[]"

    assert seen == [config.GEMINI_MODEL, config.GEMINI_MODEL_FALLBACK]


def test_rate_limit_waits_the_time_the_server_asked_for() -> None:
    """Free tier allows 20 requests/minute; only waiting clears a 429."""
    from core.translator_gemini import GeminiHTTPError, _polish_chunk

    err = GeminiHTTPError(
        429,
        '{"error":{"message":"Quota exceeded. Please retry in 28.37s.",'
        '"status":"RESOURCE_EXHAUSTED"}}',
    )
    assert err.is_rate_limit
    assert 28.0 < err.retry_after_s < 29.0

    slept: list[float] = []
    replies = [err, json.dumps(["Xin chào"])]

    def fake_call(_prompt: str) -> str:
        item = replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    with patch("core.translator_gemini._call_gemini", side_effect=fake_call):
        with patch("core.translator_gemini.time.sleep", slept.append):
            assert _polish_chunk("prompt", 1) == ["Xin chào"]

    assert slept and 28.0 < slept[0] < 29.0


def test_rate_limit_wait_is_capped() -> None:
    """A server asking for ten minutes must not stall the whole job."""
    import config
    from core.translator_gemini import GeminiHTTPError

    err = GeminiHTTPError(429, '{"error":{"message":"Please retry in 600s."}}')
    assert err.retry_after_s == config.GEMINI_RETRY_WAIT_MAX_S


def test_thinking_level_is_sent_so_it_cannot_eat_the_answer() -> None:
    """On Gemini 3 hidden reasoning shares maxOutputTokens with the reply."""
    import config
    from core.translator_gemini import _call_gemini

    sent: dict[str, dict] = {}

    def fake_post(payload: dict) -> dict:
        sent["payload"] = payload
        return {
            "candidates": [
                {"finishReason": "STOP", "content": {"parts": [{"text": "[]"}]}}
            ]
        }

    with patch("core.translator_gemini._post_gemini", side_effect=fake_post):
        with patch.object(config, "GEMINI_API_KEY", "test-key"):
            _call_gemini("hi")

    thinking = sent["payload"]["generationConfig"]["thinkingConfig"]
    assert thinking == {"thinkingLevel": config.GEMINI_THINKING_LEVEL}


def test_truncated_reply_is_reported_not_silently_accepted() -> None:
    """A cut-off answer would drop cues; the caller must see it as a failure."""
    import config
    from core.errors import TranslationError
    from core.translator_gemini import _call_gemini

    body = {
        "candidates": [
            {"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": '["a"'}]}}
        ]
    }
    with patch("core.translator_gemini._post_gemini", return_value=body):
        with patch.object(config, "GEMINI_API_KEY", "test-key"):
            with pytest.raises(TranslationError, match="MAX_TOKENS"):
                _call_gemini("hi")


def test_polish_segments_gemini_updates_translations() -> None:
    segments = [
        TranscriptSegment(0.0, 1.0, "你好", translation="xin chao"),
        TranscriptSegment(1.0, 2.0, "世界", translation="the gioi"),
    ]
    fake_response = json.dumps(["Xin chào", "Thế giới"])

    with patch("core.translator_gemini._call_gemini", return_value=fake_response):
        with patch("core.translator_gemini.gemini_polish_enabled", return_value=True):
            out = polish_segments_gemini(segments, chunk_size=2)

    assert len(out) == 2
    assert out[0].translation == "Xin chào"
    assert out[1].translation == "Thế giới"
    assert out[0].start == 0.0
    assert out[0].text == "你好"


def test_polish_skipped_when_disabled() -> None:
    segments = [TranscriptSegment(0.0, 1.0, "你好", translation="a")]
    with patch("core.translator_gemini.gemini_polish_enabled", return_value=False):
        out = polish_segments_gemini(segments)
    assert out[0].translation == "a"


def test_fallback_to_groq_when_gemini_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    from core.translator_gemini import _call_gemini, GeminiHTTPError

    monkeypatch.setattr("core.translator_gemini.config.GEMINI_API_KEY", "dummy_gemini")
    monkeypatch.setattr("core.translator_gemini.config.GROQ_API_KEY", "dummy_groq")
    monkeypatch.setattr("core.translator_gemini.config.GEMINI_MODEL_FALLBACK", "")

    # Gemini throws 429
    with patch("core.translator_gemini._post_gemini", side_effect=GeminiHTTPError(429, "rate limit")), \
         patch("core.translator_gemini._call_openai_compatible", return_value='["Câu từ Groq"]') as mock_groq:
        res = _call_gemini("Dịch sang tiếng Việt")
        assert res == '["Câu từ Groq"]'
        mock_groq.assert_called_once()


def test_custom_gemini_api_key_used_in_polish() -> None:
    from core.translator_gemini import validate_gemini_api_key

    # Test custom key passed to polish_segments_gemini
    segments = [TranscriptSegment(0.0, 1.0, "你好", translation="xin chao")]
    called_keys: list[str] = []

    def fake_call(prompt: str, api_key: str = "") -> str:
        called_keys.append(api_key)
        return json.dumps(["Xin chào người anh em"])

    with patch("core.translator_gemini._call_gemini", side_effect=fake_call):
        out = polish_segments_gemini(segments, api_key="my-custom-key-123")
        assert len(out) == 1
        assert out[0].translation == "Xin chào người anh em"
        assert called_keys == ["my-custom-key-123"]

    # Test validate_gemini_api_key empty
    valid, msg = validate_gemini_api_key("")
    assert not valid
    assert "trống" in msg

    # Test validate_gemini_api_key success
    with patch("core.translator_gemini._post_gemini", return_value={"candidates": [{"content": {"parts": [{"text": "OK"}]}}]}):
        valid, msg = validate_gemini_api_key("valid-key-xyz")
        assert valid
        assert "hợp lệ" in msg


def test_custom_gemini_model_used_in_polish() -> None:
    segments = [TranscriptSegment(0.0, 1.0, "你好", translation="xin chao")]
    called_models: list[str] = []

    def fake_call(prompt: str, api_key: str = "", model: str = "") -> str:
        called_models.append(model)
        return json.dumps(["Chào bạn"])

    with patch("core.translator_gemini._call_gemini", side_effect=fake_call):
        out = polish_segments_gemini(
            segments, api_key="test-key", model="gemini-3.1-flash-lite"
        )
        assert len(out) == 1
        assert out[0].translation == "Chào bạn"
        assert called_models == ["gemini-3.1-flash-lite"]



