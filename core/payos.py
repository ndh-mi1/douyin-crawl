"""PayOS Payment Gateway Integration & Webhook Verification."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import config
from core.account import add_credits

logger = logging.getLogger(__name__)

PAYOS_API_BASE = "https://api-merchant.payos.vn/v2/payment-requests"

ORDERS_FILE: Path | None = None


def _orders_file() -> Path:
    if ORDERS_FILE is not None:
        return ORDERS_FILE
    return config.TEMP_DIR / "payos_orders.json"


_orders_lock = threading.Lock()

CREDIT_PACKAGES: dict[str, dict[str, Any]] = {
    "pkg_50k": {
        "id": "pkg_50k",
        "name": "Gói Khám Phá (30 phút)",
        "amount": 50000,
        "credits": 30,
        "desc": "30 phút xử lý video trên App",
    },
    "pkg_100k": {
        "id": "pkg_100k",
        "name": "Gói Tiết Kiệm (70 phút)",
        "amount": 100000,
        "credits": 70,
        "desc": "70 phút xử lý video trên App",
    },
    "pkg_200k": {
        "id": "pkg_200k",
        "name": "Gói Pro (160 phút)",
        "amount": 200000,
        "credits": 160,
        "desc": "160 phút xử lý video trên App",
    },
}


def _load_orders_locked() -> dict[str, Any]:
    path = _orders_file()
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return raw
    except Exception as exc:
        logger.warning("Could not read payos_orders.json: %s", exc)
    return {}


def _save_orders_locked(data: dict[str, Any]) -> None:
    path = _orders_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def create_signature(data: dict[str, Any], checksum_key: str) -> str:
    """
    Generate PayOS HMAC-SHA256 signature by sorting keys alphabetically.

    Format: key1=value1&key2=value2...
    """
    sorted_keys = sorted(data.keys())
    parts: list[str] = []
    for k in sorted_keys:
        v = data[k]
        if v is not None:
            parts.append(f"{k}={v}")
    raw_str = "&".join(parts)
    return hmac.new(
        checksum_key.encode("utf-8"),
        raw_str.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_webhook_signature(
    webhook_data: dict[str, Any], signature: str, checksum_key: str
) -> bool:
    """Verify incoming PayOS webhook signature."""
    if not checksum_key or not signature:
        return False
    expected = create_signature(webhook_data, checksum_key)
    return hmac.compare_digest(expected, signature)


def create_payment_link(
    account_id: str,
    package_id: str,
    return_url: str = "",
    cancel_url: str = "",
) -> dict[str, Any]:
    """
    Call PayOS API to create a checkout QR payment link.

    Falls back to mock mode if PAYOS_CLIENT_ID is not configured.
    """
    pkg = CREDIT_PACKAGES.get(package_id)
    if not pkg:
        raise ValueError(f"Invalid package_id: {package_id}. Choose from: {list(CREDIT_PACKAGES.keys())}")

    client_id = os.getenv("PAYOS_CLIENT_ID", "").strip()
    api_key = os.getenv("PAYOS_API_KEY", "").strip()
    checksum_key = os.getenv("PAYOS_CHECKSUM_KEY", "").strip()

    # Generate unique 6-digit to 8-digit orderCode for PayOS
    order_code = int(time.time() * 1000) % 900000000 + 100000000
    amount = int(pkg["amount"])
    description = f"Clip {pkg['credits']}"[:25]

    # Save pending order
    with _orders_lock:
        orders = _load_orders_locked()
        orders[str(order_code)] = {
            "order_code": order_code,
            "account_id": account_id,
            "package_id": package_id,
            "credits": pkg["credits"],
            "amount": amount,
            "status": "pending",
            "created_at": time.time(),
        }
        _save_orders_locked(orders)

    # Mock mode if credentials not provided
    if not (client_id and api_key and checksum_key):
        logger.info("PayOS credentials not set; returning mock payment order %s", order_code)
        return {
            "is_mock": True,
            "order_code": order_code,
            "order_id": str(order_code),
            "amount": amount,
            "credits": pkg["credits"],
            "checkout_url": f"/api/payment/mock-checkout?order_code={order_code}",
            "qr_code": "",
            "message": "Chế độ thử nghiệm (mock PayOS): Bấm link để xác nhận thanh toán giả lập.",
        }

    payload_for_signature = {
        "amount": amount,
        "cancelUrl": cancel_url or "http://localhost:8765/#/payos-cancel",
        "description": description,
        "orderCode": order_code,
        "returnUrl": return_url or "http://localhost:8765/#/payos-success",
    }
    sig = create_signature(payload_for_signature, checksum_key)
    request_body = {**payload_for_signature, "signature": sig}

    headers = {
        "Content-Type": "application/json",
        "User-Agent": "douyintrans-server/2.0",
        "x-client-id": client_id,
        "x-api-key": api_key,
    }

    req = urllib.request.Request(
        PAYOS_API_BASE,
        data=json.dumps(request_body).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("code") == "00":
                resp_data = data.get("data", {})
                return {
                    "is_mock": False,
                    "order_code": order_code,
                    "order_id": str(order_code),
                    "amount": amount,
                    "credits": pkg["credits"],
                    "checkout_url": resp_data.get("checkoutUrl"),
                    "qr_code": resp_data.get("qrCode"),
                }
            raise RuntimeError(f"PayOS error: {data.get('desc')}")
    except Exception as exc:
        logger.error("Failed to connect to PayOS: %s", exc)
        raise RuntimeError(f"Lỗi tạo link thanh toán PayOS: {exc}") from exc


def handle_webhook_payment(
    webhook_payload: dict[str, Any],
) -> tuple[bool, str]:
    """
    Process incoming PayOS webhook notification and credit account.

    Returns:
        (success, message)
    """
    checksum_key = os.getenv("PAYOS_CHECKSUM_KEY", "").strip()
    data = webhook_payload.get("data", {})
    signature = webhook_payload.get("signature", "")

    if checksum_key:
        if not verify_webhook_signature(data, signature, checksum_key):
            logger.warning("PayOS webhook signature mismatch!")
            return False, "Chữ ký webhook không hợp lệ"

    order_code = str(data.get("orderCode") or "")
    if not order_code:
        return False, "Thiếu orderCode trong webhook data"

    with _orders_lock:
        orders = _load_orders_locked()
        order_info = orders.get(order_code)
        if not order_info:
            return False, f"Không tìm thấy đơn hàng {order_code}"

        if order_info.get("status") == "paid":
            return True, "Đơn hàng đã được cộng credit trước đó"

        account_id = order_info["account_id"]
        credits_to_add = int(order_info["credits"])

        # Credit account
        add_credits(account_id, credits_to_add, order_code=order_code)

        # Mark paid
        order_info["status"] = "paid"
        order_info["paid_at"] = time.time()
        _save_orders_locked(orders)

    logger.info("PayOS order %s paid successfully! Added %d credits to %s", order_code, credits_to_add, account_id)
    return True, f"Cộng thành công {credits_to_add} phút cho tài khoản {account_id}"


def get_order_status(order_code: int | str) -> dict[str, Any]:
    """
    Retrieve order status. If still pending locally, queries PayOS API directly
    to verify payment status. If paid on PayOS, credits account immediately.
    """
    code_str = str(order_code).strip()
    with _orders_lock:
        orders = _load_orders_locked()
        order_info = orders.get(code_str)

    if not order_info:
        return {"found": False, "status": "UNKNOWN"}

    # Already recorded as paid
    if order_info.get("status") == "paid":
        return {
            "found": True,
            "status": "PAID",
            "order_id": code_str,
            "order_code": int(code_str) if code_str.isdigit() else 0,
            "amount": order_info.get("amount", 0),
            "credits": order_info.get("credits", 0),
            "paid_at": order_info.get("paid_at"),
        }

    # If pending, query PayOS API directly to check if payment succeeded
    client_id = os.getenv("PAYOS_CLIENT_ID", "").strip()
    api_key = os.getenv("PAYOS_API_KEY", "").strip()
    if client_id and api_key and code_str.isdigit():
        try:
            req = urllib.request.Request(
                f"{PAYOS_API_BASE}/{code_str}",
                headers={
                    "User-Agent": "douyintrans-server/2.0",
                    "x-client-id": client_id,
                    "x-api-key": api_key,
                },
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data.get("code") == "00":
                    remote_data = data.get("data", {})
                    remote_status = (remote_data.get("status") or "").upper()
                    if remote_status == "PAID":
                        account_id = order_info["account_id"]
                        credits_to_add = int(order_info["credits"])
                        add_credits(account_id, credits_to_add, order_code=code_str)
                        with _orders_lock:
                            orders = _load_orders_locked()
                            if code_str in orders:
                                orders[code_str]["status"] = "paid"
                                orders[code_str]["paid_at"] = time.time()
                                _save_orders_locked(orders)
                        logger.info("PayOS order %s confirmed PAID via API check; added %d credits", code_str, credits_to_add)
                        return {
                            "found": True,
                            "status": "PAID",
                            "order_id": code_str,
                            "order_code": int(code_str),
                            "amount": order_info.get("amount", 0),
                            "credits": credits_to_add,
                            "paid_at": time.time(),
                        }
                    elif remote_status in {"CANCELLED", "EXPIRED"}:
                        with _orders_lock:
                            orders = _load_orders_locked()
                            if code_str in orders:
                                orders[code_str]["status"] = remote_status.lower()
                                _save_orders_locked(orders)
                        return {
                            "found": True,
                            "status": remote_status,
                            "order_id": code_str,
                            "order_code": int(code_str),
                            "amount": order_info.get("amount", 0),
                            "credits": order_info.get("credits", 0),
                        }
        except Exception as exc:
            logger.warning("Could not query PayOS remote status for %s: %s", code_str, exc)

    return {
        "found": True,
        "status": order_info.get("status", "pending").upper(),
        "order_id": code_str,
        "order_code": int(code_str) if code_str.isdigit() else 0,
        "amount": order_info.get("amount", 0),
        "credits": order_info.get("credits", 0),
    }

