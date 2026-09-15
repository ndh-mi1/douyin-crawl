"""Tests for Supabase Dual-Driver and Cloud Account Fallbacks."""

import json
from unittest.mock import MagicMock, patch
import pytest

import config
from core.account import (
    Account,
    add_credits,
    authenticate_account,
    consume_credit,
    get_account_by_email,
    get_account_by_id,
    get_account_by_token,
    get_or_create_account,
    register_account,
)
from core.account_supabase import (
    is_supabase_enabled,
    supabase_add_credits,
    supabase_consume_credit,
    supabase_create_account,
    supabase_get_account_by_email,
    supabase_get_account_by_id,
    supabase_get_account_by_token,
)


def test_is_supabase_enabled_default():
    # By default in test environment, Supabase env vars are empty
    with patch.object(config, "SUPABASE_URL", ""), patch.object(config, "SUPABASE_SERVICE_ROLE_KEY", ""):
        assert is_supabase_enabled() is False


def test_is_supabase_enabled_when_set():
    with patch.object(config, "SUPABASE_URL", "https://xyz.supabase.co"), patch.object(
        config, "SUPABASE_SERVICE_ROLE_KEY", "secret_key"
    ):
        assert is_supabase_enabled() is True


def test_supabase_driver_fallback_to_local_when_disabled(tmp_path):
    accounts_file = tmp_path / "accounts.json"
    with patch("core.account.ACCOUNTS_FILE", accounts_file), patch.object(
        config, "SUPABASE_URL", ""
    ), patch.object(config, "SUPABASE_SERVICE_ROLE_KEY", ""):
        ok, acc, msg = register_account("fallback@test.com", "password123")
        assert ok is True
        assert acc is not None
        assert acc.email == "fallback@test.com"
        assert acc.free_remaining == 1

        # Verify auth
        auth_ok, auth_acc, _ = authenticate_account("fallback@test.com", "password123")
        assert auth_ok is True
        assert auth_acc.account_id == acc.account_id

        # Consume credit
        c_ok, c_msg = consume_credit(acc.token, "job_fb_1")
        assert c_ok is True
        assert "lượt miễn phí" in c_msg

        # Check idempotent
        c_ok2, c_msg2 = consume_credit(acc.token, "job_fb_1")
        assert c_ok2 is True
        assert "idempotent" in c_msg2


def test_supabase_driver_mocked_calls():
    fake_row = {
        "account_id": "acc_supa_123",
        "token": "tk_supa_secret",
        "email": "supa@cloud.io",
        "password_hash": "salt$fakehash",
        "free_remaining": 1,
        "credits": 20,
        "free_used": False,
        "processed_jobs": ["job_old_1"],
        "created_at": "2026-09-07T00:00:00Z",
    }

    with patch.object(config, "SUPABASE_URL", "https://xyz.supabase.co"), patch.object(
        config, "SUPABASE_SERVICE_ROLE_KEY", "secret_key"
    ), patch("core.account_supabase._supabase_request") as mock_req:
        # 1. get_by_token
        mock_req.return_value = [fake_row]
        acc = get_account_by_token("tk_supa_secret")
        assert acc is not None
        assert acc.account_id == "acc_supa_123"
        assert acc.credits == 20
        assert acc.total_available == 21

        # 2. get_by_email
        mock_req.return_value = [fake_row]
        acc_email = get_account_by_email("supa@cloud.io")
        assert acc_email is not None
        assert acc_email.token == "tk_supa_secret"

        # 3. consume_credit RPC success
        mock_req.return_value = [{"success": True, "reason": "Trừ 1 credit thành công (lượt miễn phí)"}]
        c_ok, c_msg = consume_credit("acc_supa_123", "job_new_99")
        assert c_ok is True
        assert "lượt miễn phí" in c_msg

        # 4. add_credits
        mock_req.return_value = [{**fake_row, "credits": 20}]
        updated = add_credits("acc_supa_123", 20, order_code="12345")
        assert updated.credits == 40
