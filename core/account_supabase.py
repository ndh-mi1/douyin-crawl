"""Supabase PostgreSQL REST Client for Account & Credit Dual-Driver."""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

import config

logger = logging.getLogger(__name__)


def is_supabase_enabled() -> bool:
    """Return True if Supabase URL and Service Role Key are configured."""
    return bool(config.SUPABASE_URL and config.SUPABASE_SERVICE_ROLE_KEY)


def _supabase_request(
    endpoint: str,
    method: str = "GET",
    body: dict[str, Any] | list[Any] | None = None,
    headers: dict[str, str] | None = None,
) -> Any:
    """Execute low-level HTTPS request to Supabase PostgREST endpoint."""
    if not is_supabase_enabled():
        raise RuntimeError("Supabase credentials not configured in environment")

    base_url = config.SUPABASE_URL
    url = f"{base_url}/rest/v1/{endpoint.lstrip('/')}"

    req_headers = {
        "apikey": config.SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {config.SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Prefer": "return=representation",
    }
    if headers:
        req_headers.update(headers)

    data_bytes = None
    if body is not None:
        data_bytes = json.dumps(body).encode("utf-8")

    req = urllib.request.Request(url, data=data_bytes, headers=req_headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            content = resp.read().decode("utf-8")
            if not content:
                return None
            return json.loads(content)
    except urllib.error.HTTPError as err:
        error_body = ""
        try:
            error_body = err.read().decode("utf-8")
        except Exception:
            pass
        logger.error("Supabase API HTTP %s on %s %s: %s", err.code, method, endpoint, error_body)
        raise RuntimeError(f"Supabase error {err.code}: {error_body or err.reason}") from err
    except Exception as exc:
        logger.error("Supabase connection error on %s %s: %s", method, endpoint, exc)
        raise


def supabase_get_account_by_token(token: str) -> dict[str, Any] | None:
    """Find account row by secret bearer token."""
    clean = (token or "").strip()
    if not clean:
        return None
    encoded = urllib.parse.quote(clean)
    endpoint = f"accounts?token=eq.{encoded}&select=*"
    rows = _supabase_request(endpoint, method="GET")
    if isinstance(rows, list) and rows:
        return rows[0]
    return None


def supabase_get_account_by_id(account_id: str) -> dict[str, Any] | None:
    """Find account row by account_id."""
    clean = (account_id or "").strip()
    if not clean:
        return None
    encoded = urllib.parse.quote(clean)
    endpoint = f"accounts?account_id=eq.{encoded}&select=*"
    rows = _supabase_request(endpoint, method="GET")
    if isinstance(rows, list) and rows:
        return rows[0]
    return None


def supabase_get_account_by_email(email: str) -> dict[str, Any] | None:
    """Find account row by lowercase email."""
    clean = (email or "").strip().lower()
    if not clean:
        return None
    encoded = urllib.parse.quote(clean)
    endpoint = f"accounts?email=eq.{encoded}&select=*"
    rows = _supabase_request(endpoint, method="GET")
    if isinstance(rows, list) and rows:
        return rows[0]
    return None


def _supabase_auth_request(
    endpoint: str,
    method: str = "GET",
    body: dict[str, Any] | None = None,
) -> Any:
    """Execute HTTPS request to Supabase GoTrue Auth API."""
    if not is_supabase_enabled():
        raise RuntimeError("Supabase credentials not configured in environment")

    base_url = config.SUPABASE_URL
    url = f"{base_url}/auth/v1/{endpoint.lstrip('/')}"

    req_headers = {
        "apikey": config.SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {config.SUPABASE_SERVICE_ROLE_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    data_bytes = None
    if body is not None:
        data_bytes = json.dumps(body).encode("utf-8")

    req = urllib.request.Request(url, data=data_bytes, headers=req_headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            content = resp.read().decode("utf-8")
            if not content:
                return None
            return json.loads(content)
    except urllib.error.HTTPError as err:
        error_body = ""
        try:
            error_body = err.read().decode("utf-8")
        except Exception:
            pass
        logger.warning("Supabase Auth API HTTP %s on %s %s: %s", err.code, method, endpoint, error_body)
        raise RuntimeError(f"Supabase Auth error {err.code}: {error_body or err.reason}") from err
    except Exception as exc:
        logger.warning("Supabase Auth connection error on %s %s: %s", method, endpoint, exc)
        raise


def supabase_sync_auth_user(email: str, password: str = "") -> str | None:
    """
    Create or verify user in Supabase Authentication (auth.users tab).

    Sets email_confirm: True so user is immediately verified without email click.
    Returns auth user id (UUID) if successful.
    """
    clean_email = (email or "").strip().lower()
    if not clean_email or "@" not in clean_email:
        return None

    payload = {
        "email": clean_email,
        "email_confirm": True,
    }
    if password:
        payload["password"] = password

    try:
        res = _supabase_auth_request("admin/users", method="POST", body=payload)
        if isinstance(res, dict) and res.get("id"):
            logger.info("Created user in Supabase Authentication: %s (id: %s)", clean_email, res["id"])
            return str(res["id"])
    except Exception as exc:
        logger.info("User already exists or could not create in auth.users: %s", exc)
    return None


def supabase_create_account(
    account_id: str,
    token: str,
    email: str = "",
    password_hash: str = "",
    free_remaining: int | None = None,
    credits: int = 0,
    raw_password: str = "",
) -> dict[str, Any]:
    """Insert a new account into Supabase accounts table and sync to auth.users."""
    import config as _cfg

    if free_remaining is None:
        free_remaining = int(getattr(_cfg, "FREE_MINUTES", 10) or 10)
    clean_email = email.strip().lower()

    # Sync to Supabase Authentication tab (auth.users)
    if clean_email and raw_password:
        try:
            supabase_sync_auth_user(clean_email, raw_password)
        except Exception as exc:
            logger.warning("Could not sync to Supabase auth.users: %s", exc)

    payload = {
        "account_id": account_id,
        "token": token,
        "email": clean_email or None,
        "password_hash": password_hash,
        "free_remaining": free_remaining,
        "credits": credits,
        "free_used": False,
        "processed_jobs": [],
    }
    rows = _supabase_request("accounts", method="POST", body=payload)
    if isinstance(rows, list) and rows:
        return rows[0]
    return payload


def supabase_consume_credit(
    target_token_or_id: str,
    job_id: str,
    minutes: int = 1,
) -> tuple[bool, str]:
    """
    Deduct minutes via Supabase RPC or REST fallback.

    Returns:
        (success, reason)
    """
    clean_target = (target_token_or_id or "").strip()
    clean_job = (job_id or "").strip()
    need = max(1, int(minutes))
    if not clean_target or not clean_job:
        return False, "Thiếu thông tin tài khoản hoặc job_id"

    # 1. Try atomic RPC if function is deployed
    try:
        rpc_result = _supabase_request(
            "rpc/consume_credit_atomic",
            method="POST",
            body={
                "target_token_or_id": clean_target,
                "job_uuid": clean_job,
                "p_minutes": need,
            },
        )
        if isinstance(rpc_result, list) and rpc_result:
            first = rpc_result[0]
            return bool(first.get("success")), str(first.get("reason", ""))
        if isinstance(rpc_result, dict) and "success" in rpc_result:
            return bool(rpc_result.get("success")), str(rpc_result.get("reason", ""))
    except Exception as rpc_err:
        logger.debug("consume_credit_atomic RPC failed or not installed, falling back to REST: %s", rpc_err)

    # 2. REST Fallback
    acc = supabase_get_account_by_token(clean_target) or supabase_get_account_by_id(clean_target)
    if not acc:
        return False, "Tài khoản không tồn tại"

    processed = acc.get("processed_jobs") or []
    if clean_job in processed:
        return True, "Đã trừ credit trước đó (idempotent)"

    free_rem = int(acc.get("free_remaining") or 0)
    paid_credits = int(acc.get("credits") or 0)
    if free_rem + paid_credits < need:
        return False, f"Tài khoản không đủ phút (cần {need}, còn {free_rem + paid_credits})"

    from_free = min(free_rem, need)
    from_paid = need - from_free
    patch_body: dict[str, Any] = {
        "free_remaining": free_rem - from_free,
        "credits": paid_credits - from_paid,
        "processed_jobs": [*processed, clean_job],
    }
    if from_free > 0:
        patch_body["free_used"] = True

    parts: list[str] = []
    if from_free:
        parts.append(f"{from_free} phút miễn phí")
    if from_paid:
        parts.append(f"{from_paid} phút PayOS")
    deducted_from = " + ".join(parts)

    account_id = acc["account_id"]
    endpoint = f"accounts?account_id=eq.{urllib.parse.quote(account_id)}"
    _supabase_request(endpoint, method="PATCH", body=patch_body)
    return True, f"Trừ {need} phút thành công ({deducted_from})"


def supabase_add_credits(account_id: str, amount: int) -> dict[str, Any]:
    """Add purchased PayOS credits to Supabase account."""
    clean_id = (account_id or "").strip()
    acc = supabase_get_account_by_id(clean_id) or supabase_get_account_by_token(clean_id)
    if not acc:
        raise ValueError(f"Account {clean_id} not found in Supabase")

    current = int(acc.get("credits") or 0)
    new_balance = current + max(0, int(amount))
    endpoint = f"accounts?account_id=eq.{urllib.parse.quote(acc['account_id'])}"
    _supabase_request(endpoint, method="PATCH", body={"credits": new_balance})
    acc["credits"] = new_balance
    return acc


def supabase_update_account_gemini_key(account_id: str, gemini_api_key: str) -> bool:
    """Update user's personal Google Gemini API key in Supabase."""
    clean_id = (account_id or "").strip()
    clean_key = (gemini_api_key or "").strip()
    acc = supabase_get_account_by_id(clean_id) or supabase_get_account_by_token(clean_id)
    if not acc:
        return False
    endpoint = f"accounts?account_id=eq.{urllib.parse.quote(acc['account_id'])}"
    try:
        _supabase_request(endpoint, method="PATCH", body={"gemini_api_key": clean_key})
        return True
    except Exception as exc:
        logger.warning("Could not update gemini_api_key in Supabase: %s", exc)
        return False
