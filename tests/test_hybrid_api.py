"""Integration tests for Hybrid Web MVP + Windows App APIs."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import config
import webui
from core.account import add_credits, get_or_create_account, consume_credit
from core.job_queue import cleanup_expired_jobs, web_queue
from core.payos import CREDIT_PACKAGES, create_signature
from core.pipeline import JobStatus, write_status


@pytest.fixture
def hybrid_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    jobs = tmp_path / "jobs"
    out = tmp_path / "output"
    temp = tmp_path / "temp"
    jobs.mkdir()
    out.mkdir()
    temp.mkdir()

    monkeypatch.setattr(config, "JOBS_DIR", jobs)
    monkeypatch.setattr(config, "OUTPUT_DIR", out)
    monkeypatch.setattr(config, "TEMP_DIR", temp)
    monkeypatch.setattr(config, "PUBLISH_DIR", out / "reels")
    monkeypatch.setattr(config, "SUPABASE_URL", "")
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "")

    import core.account
    monkeypatch.setattr(core.account, "ACCOUNTS_FILE", temp / "accounts.json")

    monkeypatch.setattr(webui.config, "JOBS_DIR", jobs)
    monkeypatch.setattr(webui.config, "OUTPUT_DIR", out)
    monkeypatch.setattr(webui.config, "TEMP_DIR", temp)
    monkeypatch.setattr(webui.config, "PUBLISH_DIR", out / "reels")
    monkeypatch.setattr(webui.config, "SUPABASE_URL", "")
    monkeypatch.setattr(webui.config, "SUPABASE_SERVICE_ROLE_KEY", "")
    monkeypatch.delenv("PAYOS_CLIENT_ID", raising=False)
    monkeypatch.delenv("PAYOS_API_KEY", raising=False)
    monkeypatch.delenv("PAYOS_CHECKSUM_KEY", raising=False)

    # Start queue worker
    web_queue.start()

    app = webui.create_app()
    with TestClient(app) as client:
        yield client, jobs, out, temp


def test_account_me_auto_creates(hybrid_client):
    client, _, _, _ = hybrid_client
    res = client.get("/api/account/me")
    assert res.status_code == 200
    data = res.json()
    assert data["account_id"].startswith("acc_")
    assert data["token"].startswith("tk_")
    assert data["free_remaining"] == 10
    assert data["credits"] == 0
    assert data["total_available"] == 10
    assert data["can_process"] is True
    assert len(data["packages"]) == 3

    # Query again with the same token returns the same account
    token = data["token"]
    res2 = client.get(f"/api/account/me?token={token}")
    assert res2.status_code == 200
    assert res2.json()["account_id"] == data["account_id"]


def test_payment_create_order_and_mock_checkout(hybrid_client):
    client, _, _, _ = hybrid_client
    acc_res = client.get("/api/account/me")
    token = acc_res.json()["token"]

    order_res = client.post(
        "/api/payment/create-order",
        data={"package_id": "pkg_50k", "account_token": token},
    )
    assert order_res.status_code == 200
    order_data = order_res.json()
    assert order_data["is_mock"] is True
    assert order_data["credits"] == 30
    order_code = order_data["order_code"]

    # Perform mock checkout
    checkout_res = client.get(f"/api/payment/mock-checkout?order_code={order_code}")
    assert checkout_res.status_code == 200
    assert "Giả lập thanh toán thành công" in checkout_res.text

    # Verify credits added
    acc_after = client.get(f"/api/account/me?token={token}").json()
    assert acc_after["credits"] == 30
    assert acc_after["total_available"] == 40  # 10 free + 30 paid


def test_payment_webhook_with_signature(hybrid_client, monkeypatch):
    client, _, _, _ = hybrid_client
    checksum = "test_checksum_secret_key_123"
    monkeypatch.setenv("PAYOS_CHECKSUM_KEY", checksum)

    acc = get_or_create_account()
    order_code = 99887766

    # Manually register an order
    from core.payos import _save_orders_locked, _load_orders_locked
    orders = _load_orders_locked()
    orders[str(order_code)] = {
        "order_code": order_code,
        "account_id": acc.account_id,
        "package_id": "pkg_100k",
        "credits": 70,
        "amount": 100000,
        "status": "pending",
        "created_at": time.time(),
    }
    _save_orders_locked(orders)

    webhook_data = {
        "amount": 100000,
        "description": "70 phút",
        "orderCode": order_code,
    }
    sig = create_signature(webhook_data, checksum)

    # Wrong signature rejected
    bad_res = client.post(
        "/api/payment/webhook",
        json={"data": webhook_data, "signature": "invalid_sig"},
    )
    assert bad_res.json()["error"] == -1

    # Valid signature accepted
    good_res = client.post(
        "/api/payment/webhook",
        json={"data": webhook_data, "signature": sig},
    )
    assert good_res.status_code == 200
    assert good_res.json()["error"] == 0

    # Account credited
    acc_check = client.get(f"/api/account/me?token={acc.token}").json()
    assert acc_check["credits"] == 70


def test_app_check_license_and_deduct_credit(hybrid_client):
    client, _, _, _ = hybrid_client

    # Missing token -> 401
    assert client.get("/api/app/check-license").status_code == 401

    # Invalid token -> 404
    assert client.get("/api/app/check-license?token=fake_tok").status_code == 404

    # Valid token
    acc = get_or_create_account()
    lic_res = client.get(f"/api/app/check-license?token={acc.token}")
    assert lic_res.status_code == 200
    data = lic_res.json()
    assert data["valid"] is True
    assert data["can_process"] is True
    assert data["free_remaining"] == 10

    # Deduct 1 minute (default)
    deduct_res = client.post(
        "/api/app/deduct-credit",
        data={"token": acc.token, "job_id": "app_job_001"},
    )
    assert deduct_res.status_code == 200
    assert deduct_res.json()["success"] is True
    assert deduct_res.json().get("minutes_charged", 1) == 1

    # Check remaining
    lic_res2 = client.get(f"/api/app/check-license?token={acc.token}")
    assert lic_res2.json()["total_available"] == 9
    assert lic_res2.json()["minutes_remaining"] == 9
    assert lic_res2.json()["can_process"] is True

    # Deduct by duration_s (71s → 2 minutes)
    deduct_dur = client.post(
        "/api/app/deduct-credit",
        data={"token": acc.token, "job_id": "app_job_002", "duration_s": "71"},
    )
    assert deduct_dur.status_code == 200
    assert deduct_dur.json()["minutes_charged"] == 2
    assert client.get(f"/api/app/check-license?token={acc.token}").json()["total_available"] == 7

    # Idempotent: deducting same job_id again succeeds without error
    deduct_again = client.post(
        "/api/app/deduct-credit",
        data={"token": acc.token, "job_id": "app_job_001"},
    )
    assert deduct_again.status_code == 200
    assert "idempotent" in deduct_again.json()["reason"]


def test_disclaimer_and_credit_exhaustion_gates(hybrid_client):
    client, jobs, out, _ = hybrid_client

    # 1. Disclaimer rejection when explicit false
    res_disclaimer = client.post(
        "/api/jobs",
        data={"disclaimer_accepted": "false"},
        files={"video": ("c.mp4", b"\x00\x00\x00\x18ftypmp42", "video/mp4")},
    )
    assert res_disclaimer.status_code == 400
    assert "tr\xe1ch nhi\u1ec7m n\u1ed9i dung" in res_disclaimer.json()["detail"]

    # 2. Credit exhaustion gate
    acc = get_or_create_account()
    consume_credit(acc.token, "exhaust_job_1", minutes=10)  # Uses all free minutes

    res_empty = client.post(
        "/api/jobs",
        data={"account_token": acc.token, "disclaimer_accepted": "true"},
        files={"video": ("c.mp4", b"\x00\x00\x00\x18ftypmp42", "video/mp4")},
    )
    assert res_empty.status_code == 402
    assert "hết phút" in res_empty.json()["detail"]


def test_queue_status_and_ttl_cleanup(hybrid_client):
    client, jobs, out, _ = hybrid_client

    # Queue status endpoint
    q_res = client.get("/api/jobs/dummy_job/queue-status")
    assert q_res.status_code == 200
    assert "is_active" in q_res.json()

    # TTL Cleanup
    old_job = jobs / "old_expired_job"
    old_job.mkdir()
    old_out = out / "old_video.mp4"
    old_out.write_bytes(b"old video content")
    st = JobStatus(
        job_id="old_expired_job",
        status="done",
        output=str(old_out),
        artifacts={"output": str(old_out)},
    )
    st_file = old_job / "status.json"
    write_status(st_file, st)

    # Mock time to 25 hours in past
    import os
    past_time = time.time() - (25 * 3600)
    os.utime(st_file, (past_time, past_time))

    cleaned = cleanup_expired_jobs(max_age_hours=24.0)
    assert cleaned == 1
    assert not old_job.is_dir()
    assert not old_out.is_file()


def test_app_download_and_package_info(hybrid_client):
    client, _, _, _ = hybrid_client

    # Package info endpoint
    info_res = client.get("/api/app/package-info")
    assert info_res.status_code == 200
    info = info_res.json()
    assert "available" in info
    assert "filename" in info
    assert "url" in info

    # Download endpoint
    dl_res = client.get("/api/app/download", headers={"Range": "bytes=0-100"})
    assert dl_res.status_code in (200, 206)
    cd = dl_res.headers.get("content-disposition", "").lower()
    assert "attachment" in cd
    assert "douyintrans-app-windows.zip" in cd or "douyin-vi-app-windows.zip" in cd


def test_auth_register_and_login(hybrid_client):
    client, _, _, _ = hybrid_client

    # 1. Invalid email
    bad_email = client.post("/api/auth/register", json={"email": "invalid", "password": "12345678password"})
    assert bad_email.status_code == 400

    # 2. Short password
    bad_pw = client.post("/api/auth/register", json={"email": "testuser@example.com", "password": "123"})
    assert bad_pw.status_code == 400

    # 3. Successful registration
    reg = client.post("/api/auth/register", json={"email": "testuser@example.com", "password": "securepassword123"})
    assert reg.status_code == 200
    data = reg.json()
    assert data["email"] == "testuser@example.com"
    assert data["token"].startswith("tk_")
    assert data["free_remaining"] == 10
    token = data["token"]

    # 4. Duplicate registration
    dup = client.post("/api/auth/register", json={"email": "testuser@example.com", "password": "securepassword123"})
    assert dup.status_code == 400

    # 5. Login wrong password
    wrong_pw = client.post("/api/auth/login", json={"email": "testuser@example.com", "password": "wrongpassword"})
    assert wrong_pw.status_code == 401

    # 6. Login correct password
    login = client.post("/api/auth/login", json={"email": "testuser@example.com", "password": "securepassword123"})
    assert login.status_code == 200
    login_data = login.json()
    assert login_data["token"] == token
    assert login_data["email"] == "testuser@example.com"
    assert login_data["free_remaining"] == 10

    # 7. Logout
    logout = client.post("/api/auth/logout")
    assert logout.status_code == 200


def test_nextjs_routes(hybrid_client):
    client, _, _, _ = hybrid_client

    # 1. /next redirects to /
    res_next = client.get("/next", follow_redirects=True)
    assert res_next.status_code == 200
    assert "Douyin" in res_next.text

    # 2. /dich-le returns HTML
    res_dl = client.get("/dich-le")
    assert res_dl.status_code == 200

    # 3. /kenh-next returns HTML
    res_k = client.get("/kenh-next")
    assert res_k.status_code == 200

    # 4. /terms returns HTML
    res_terms = client.get("/terms")
    assert res_terms.status_code == 200
    assert "Điều Khoản Dịch Vụ" in res_terms.text or "terms" in res_terms.text.lower()

    # 5. /privacy returns HTML
    res_priv = client.get("/privacy")
    assert res_priv.status_code == 200
    assert "Bảo Mật" in res_priv.text or "privacy" in res_priv.text.lower()

    # 6. /refund returns HTML
    res_ref = client.get("/refund")
    assert res_ref.status_code == 200
    assert "Hoàn Tiền" in res_ref.text or "refund" in res_ref.text.lower()


def test_auth_google_oauth_flow(hybrid_client, monkeypatch):
    client, _, _, _ = hybrid_client

    # 1. Missing access token
    bad_req = client.post("/api/auth/google", json={})
    assert bad_req.status_code == 400

    # 2. Missing Supabase config
    monkeypatch.setattr(config, "SUPABASE_URL", "")
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "")
    no_supabase = client.post("/api/auth/google", json={"access_token": "mock_token"})
    assert no_supabase.status_code == 500

    # 3. Successful Google Auth with mocked Supabase verification
    monkeypatch.setattr(config, "SUPABASE_URL", "https://mock.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "mock_key")

    from unittest.mock import MagicMock, patch

    fake_db = {}

    def fake_urlopen(req, *args, **kwargs):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        mock = MagicMock()
        mock.__enter__.return_value = mock
        mock.__exit__.return_value = None

        if "/auth/v1/user" in url:
            mock.read.return_value = b'{"id": "usr_123", "email": "creator@gmail.com"}'
            return mock

        if "accounts" in url:
            unquoted = urllib.parse.unquote(url)
            if req.get_method() == "GET":
                if "creator@gmail.com" in unquoted and "creator@gmail.com" in fake_db:
                    row = fake_db["creator@gmail.com"]
                    mock.read.return_value = json.dumps([row]).encode("utf-8")
                else:
                    mock.read.return_value = b"[]"
            elif req.get_method() == "POST":
                body = json.loads(req.data.decode("utf-8"))
                fake_db[body["email"]] = body
                mock.read.return_value = json.dumps([body]).encode("utf-8")
            return mock

        mock.read.return_value = b"{}"
        return mock

    import json
    with patch("urllib.request.urlopen", side_effect=fake_urlopen):
        res = client.post("/api/auth/google", json={"access_token": "valid_google_oauth_token"})
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert data["email"] == "creator@gmail.com"
        assert data["token"].startswith("tk_")
        assert data["free_remaining"] == 10
        token = data["token"]

        # 4. Subsequent login returns existing account
        res2 = client.post("/api/auth/google", json={"access_token": "valid_google_oauth_token"})
        assert res2.status_code == 200
        data2 = res2.json()
        assert data2["token"] == token
        assert data2["email"] == "creator@gmail.com"



