"""Blocking idle sleep during a long batch, and failing softly when we cannot."""

from __future__ import annotations

from unittest.mock import patch

from core.keep_awake import (
    ES_AWAYMODE_REQUIRED,
    ES_CONTINUOUS,
    ES_SYSTEM_REQUIRED,
    RELEASE_FLAGS,
    KeepAwake,
)


def test_keep_awake_asks_windows_to_stay_awake_then_releases_on_exit() -> None:
    calls: list[int] = []

    with KeepAwake(setter=lambda flags: calls.append(flags) or 1) as guard:
        assert guard.active is True
        assert calls == [ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_AWAYMODE_REQUIRED]

    assert calls[-1] == RELEASE_FLAGS
    assert guard.active is False


def test_keep_awake_releases_the_request_even_when_the_batch_raises() -> None:
    calls: list[int] = []

    try:
        with KeepAwake(setter=lambda flags: calls.append(flags) or 1):
            raise RuntimeError("job failed")
    except RuntimeError:
        pass

    assert calls[-1] == RELEASE_FLAGS


def test_keep_awake_is_a_no_op_when_the_platform_has_no_such_call() -> None:
    with patch("core.keep_awake._windows_setter", return_value=None):
        with KeepAwake() as guard:
            assert guard.active is False


def test_keep_awake_does_not_raise_when_the_windows_call_fails() -> None:
    def boom(_flags: int) -> int:
        raise OSError("kernel32 exploded")

    with KeepAwake(setter=boom) as guard:
        assert guard.active is False


def test_keep_awake_stays_inactive_when_windows_refuses_the_request() -> None:
    """A zero return means the request was rejected, so do not claim success."""
    with KeepAwake(setter=lambda _flags: 0) as guard:
        assert guard.active is False
