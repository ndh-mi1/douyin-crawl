"""Unit tests for core/account.py."""

from __future__ import annotations

from pathlib import Path
import pytest

from core.account import (
    Account,
    add_credits,
    consume_credit,
    get_account_by_token,
    get_or_create_account,
)


@pytest.fixture(autouse=True)
def clean_accounts_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    file_path = tmp_path / "accounts.json"
    import core.account

    monkeypatch.setattr(core.account, "ACCOUNTS_FILE", file_path)


def test_create_new_account():
    acc = get_or_create_account(token=None)
    assert acc.account_id.startswith("acc_")
    assert acc.token.startswith("tk_")
    assert acc.free_remaining == 1
    assert acc.credits == 0
    assert acc.free_used is False
    assert acc.total_available == 1
    assert acc.can_process() is True


def test_get_existing_account_by_token():
    acc = get_or_create_account()
    found = get_account_by_token(acc.token)
    assert found is not None
    assert found.account_id == acc.account_id


def test_consume_credit_free_first():
    acc = get_or_create_account()
    ok, msg = consume_credit(acc.token, "job_1")
    assert ok is True
    assert "lượt miễn phí" in msg

    found = get_account_by_token(acc.token)
    assert found.free_remaining == 0
    assert found.free_used is True
    assert found.credits == 0
    assert found.total_available == 0
    assert found.can_process() is False


def test_consume_credit_idempotency():
    acc = get_or_create_account()
    ok1, _ = consume_credit(acc.token, "job_same")
    assert ok1 is True

    # Consuming again with same job_id does not deduct again
    ok2, msg2 = consume_credit(acc.token, "job_same")
    assert ok2 is True
    assert "idempotent" in msg2

    found = get_account_by_token(acc.token)
    assert found.free_remaining == 0
    assert found.credits == 0


def test_add_and_consume_paid_credits():
    acc = get_or_create_account()
    # Use free credit
    consume_credit(acc.token, "job_free")

    # Add 20 credits via PayOS
    updated = add_credits(acc.account_id, 20, order_code="12345")
    assert updated.credits == 20
    assert updated.free_remaining == 0
    assert updated.total_available == 20

    # Consume 1 paid credit
    ok, msg = consume_credit(acc.token, "job_paid_1")
    assert ok is True
    assert "PayOS" in msg

    found = get_account_by_token(acc.token)
    assert found.credits == 19
    assert found.total_available == 19


def test_consume_credit_fails_when_exhausted():
    acc = get_or_create_account()
    consume_credit(acc.token, "job_free")

    # Try consuming another job when balance is 0
    ok, msg = consume_credit(acc.token, "job_exhausted")
    assert ok is False
    assert "không đủ credit" in msg
