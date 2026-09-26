"""Unit tests for core/account.py (credit = minute)."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.account import (
    add_credits,
    consume_credit,
    get_account_by_token,
    get_or_create_account,
    minutes_to_charge,
)


@pytest.fixture(autouse=True)
def clean_accounts_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    file_path = tmp_path / "accounts.json"
    import core.account

    monkeypatch.setattr(core.account, "ACCOUNTS_FILE", file_path)


def test_minutes_to_charge_ceil():
    assert minutes_to_charge(0) == 1
    assert minutes_to_charge(1) == 1
    assert minutes_to_charge(60) == 1
    assert minutes_to_charge(61) == 2
    assert minutes_to_charge(71) == 2
    assert minutes_to_charge(180) == 3
    assert minutes_to_charge(None) == 1


def test_create_new_account_free_10_minutes():
    acc = get_or_create_account(token=None)
    assert acc.account_id.startswith("acc_")
    assert acc.token.startswith("tk_")
    assert acc.free_remaining == 10
    assert acc.credits == 0
    assert acc.free_used is False
    assert acc.total_available == 10
    assert acc.can_process() is True
    assert acc.can_process(10) is True
    assert acc.can_process(11) is False


def test_get_existing_account_by_token():
    acc = get_or_create_account()
    found = get_account_by_token(acc.token)
    assert found is not None
    assert found.account_id == acc.account_id


def test_consume_credit_free_first():
    acc = get_or_create_account()
    ok, msg = consume_credit(acc.token, "job_1", minutes=1)
    assert ok is True
    assert "miễn phí" in msg

    found = get_account_by_token(acc.token)
    assert found.free_remaining == 9
    assert found.free_used is True
    assert found.credits == 0
    assert found.total_available == 9


def test_consume_multi_minutes_splits_free_and_paid():
    acc = get_or_create_account()
    # Burn free down to 1
    consume_credit(acc.token, "burn", minutes=9)
    add_credits(acc.account_id, 5)
    ok, msg = consume_credit(acc.token, "mix_job", minutes=3)
    assert ok is True
    found = get_account_by_token(acc.token)
    assert found.free_remaining == 0
    assert found.credits == 3  # 5 - 2 paid after 1 free
    assert found.total_available == 3


def test_consume_credit_idempotency():
    acc = get_or_create_account()
    ok1, _ = consume_credit(acc.token, "job_same", minutes=2)
    assert ok1 is True

    ok2, msg2 = consume_credit(acc.token, "job_same", minutes=2)
    assert ok2 is True
    assert "idempotent" in msg2

    found = get_account_by_token(acc.token)
    assert found.free_remaining == 8


def test_add_and_consume_paid_credits():
    acc = get_or_create_account()
    consume_credit(acc.token, "job_free_all", minutes=10)

    updated = add_credits(acc.account_id, 20, order_code="12345")
    assert updated.credits == 20
    assert updated.free_remaining == 0
    assert updated.total_available == 20

    ok, msg = consume_credit(acc.token, "job_paid_1", minutes=2)
    assert ok is True
    assert "PayOS" in msg

    found = get_account_by_token(acc.token)
    assert found.credits == 18
    assert found.total_available == 18


def test_consume_credit_fails_when_exhausted():
    acc = get_or_create_account()
    consume_credit(acc.token, "job_free_all", minutes=10)

    ok, msg = consume_credit(acc.token, "job_exhausted", minutes=1)
    assert ok is False
    assert "không đủ" in msg
