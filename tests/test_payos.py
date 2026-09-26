"""Unit tests for core/payos.py."""

from __future__ import annotations

from pathlib import Path
import pytest

from core.account import get_account_by_id, get_or_create_account
from core.payos import (
    create_payment_link,
    create_signature,
    handle_webhook_payment,
    verify_webhook_signature,
)


@pytest.fixture(autouse=True)
def clean_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import core.account
    import core.payos

    monkeypatch.setattr(core.account, "ACCOUNTS_FILE", tmp_path / "accounts.json")
    monkeypatch.setattr(core.payos, "ORDERS_FILE", tmp_path / "payos_orders.json")
    monkeypatch.delenv("PAYOS_CLIENT_ID", raising=False)
    monkeypatch.delenv("PAYOS_API_KEY", raising=False)
    monkeypatch.delenv("PAYOS_CHECKSUM_KEY", raising=False)


def test_create_and_verify_signature():
    checksum_key = "test_checksum_secret_123"
    data = {
        "orderCode": 123456,
        "amount": 50000,
        "description": "Clip 20",
        "cancelUrl": "http://cancel",
        "returnUrl": "http://return",
    }
    sig = create_signature(data, checksum_key)
    assert isinstance(sig, str) and len(sig) == 64  # sha256 hex length

    assert verify_webhook_signature(data, sig, checksum_key) is True

    # Tampered data fails
    bad_data = dict(data)
    bad_data["amount"] = 99999
    assert verify_webhook_signature(bad_data, sig, checksum_key) is False


def test_create_payment_link_mock():
    acc = get_or_create_account()
    res = create_payment_link(acc.account_id, "pkg_50k")
    assert res["is_mock"] is True
    assert res["credits"] == 30
    assert res["amount"] == 50000
    assert "order_code" in res
    assert "mock-checkout" in res["checkout_url"]


def test_create_payment_link_pkg_200k():
    acc = get_or_create_account()
    res = create_payment_link(acc.account_id, "pkg_200k")
    assert res["credits"] == 160
    assert res["amount"] == 200000


def test_handle_webhook_payment_success_and_idempotency(monkeypatch: pytest.MonkeyPatch):
    checksum = "secret_chk_key"
    monkeypatch.setenv("PAYOS_CHECKSUM_KEY", checksum)

    acc = get_or_create_account()
    assert acc.credits == 0

    link_res = create_payment_link(acc.account_id, "pkg_50k")
    order_code = link_res["order_code"]

    webhook_data = {
        "orderCode": order_code,
        "amount": 50000,
        "description": "30 phút",
        "status": "PAID",
    }
    sig = create_signature(webhook_data, checksum)
    webhook_payload = {
        "code": "00",
        "desc": "success",
        "data": webhook_data,
        "signature": sig,
    }

    ok, msg = handle_webhook_payment(webhook_payload)
    assert ok is True
    assert "30" in msg

    # Verify account balance increased
    refreshed = get_account_by_id(acc.account_id)
    assert refreshed is not None
    assert refreshed.credits == 30

    # Idempotent retry does not add credits again
    ok2, msg2 = handle_webhook_payment(webhook_payload)
    assert ok2 is True
    assert "trước đó" in msg2

    refreshed2 = get_account_by_id(acc.account_id)
    assert refreshed2.credits == 30


def test_get_order_status():
    from core.payos import get_order_status

    acc = get_or_create_account()
    res = create_payment_link(acc.account_id, "pkg_50k")
    order_code = res["order_code"]

    # Initial pending status
    st = get_order_status(order_code)
    assert st["found"] is True
    assert st["status"] == "PENDING"
    assert st["credits"] == 30

    # Non-existent order
    st_unknown = get_order_status(999999999)
    assert st_unknown["found"] is False
