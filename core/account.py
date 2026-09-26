"""Account & Credit Management for Douyin Tool (Hybrid Web & App)."""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import config

logger = logging.getLogger(__name__)

ACCOUNTS_FILE: Path | None = None


def _accounts_file() -> Path:
    if ACCOUNTS_FILE is not None:
        return ACCOUNTS_FILE
    return config.TEMP_DIR / "accounts.json"


_lock = threading.Lock()


@dataclass
class Account:
    account_id: str
    token: str
    email: str = ""
    password_hash: str = ""
    free_remaining: int = field(default_factory=lambda: int(config.FREE_MINUTES))
    credits: int = 0
    free_used: bool = False
    processed_jobs: list[str] = field(default_factory=list)
    gemini_api_key: str = ""
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @property
    def total_available(self) -> int:
        """Total minutes remaining (free + purchased)."""
        return max(0, self.free_remaining) + max(0, self.credits)

    def can_process(self, minutes: int = 1) -> bool:
        need = max(1, int(minutes))
        return self.total_available >= need


def minutes_to_charge(duration_s: float | int | None) -> int:
    """
    Billable minutes for a source video.

    Rule: max(1, ceil(duration_s / 60)). Missing/invalid duration → 1 minute.
    """
    import math

    try:
        secs = float(duration_s) if duration_s is not None else 0.0
    except (TypeError, ValueError):
        secs = 0.0
    if secs <= 0:
        return 1
    return max(1, int(math.ceil(secs / 60.0)))


def _default_free_minutes() -> int:
    return max(0, int(getattr(config, "FREE_MINUTES", 10) or 10))


def _load_accounts_locked() -> dict[str, dict[str, Any]]:
    path = _accounts_file()
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            return raw
    except Exception as exc:
        logger.warning("Could not read accounts file: %s", exc)
    return {}


def _save_accounts_locked(data: dict[str, dict[str, Any]]) -> None:
    path = _accounts_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_suffix(".tmp")
    temp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temp_path.replace(path)


def get_account_by_token(token: str) -> Account | None:
    """Find an account by secret bearer token."""
    clean = (token or "").strip()
    if not clean:
        return None

    from core.account_supabase import is_supabase_enabled, supabase_get_account_by_token

    if is_supabase_enabled():
        try:
            row = supabase_get_account_by_token(clean)
            if row:
                return Account(
                    account_id=row["account_id"],
                    token=row["token"],
                    email=row.get("email") or "",
                    password_hash=row.get("password_hash") or "",
                    free_remaining=int(row.get("free_remaining") or 0),
                    credits=int(row.get("credits") or 0),
                    free_used=bool(row.get("free_used")),
                    processed_jobs=list(row.get("processed_jobs") or []),
                    gemini_api_key=str(row.get("gemini_api_key") or ""),
                    created_at=str(row.get("created_at") or ""),
                )
        except Exception as exc:
            logger.error("Supabase get_account_by_token error, falling back to local: %s", exc)

    with _lock:
        data = _load_accounts_locked()
        for item in data.values():
            if item.get("token") == clean:
                return Account(**item)
    return None


def get_account_by_id(account_id: str) -> Account | None:
    """Find an account by its unique account_id."""
    clean = (account_id or "").strip()
    if not clean:
        return None

    from core.account_supabase import is_supabase_enabled, supabase_get_account_by_id

    if is_supabase_enabled():
        try:
            row = supabase_get_account_by_id(clean)
            if row:
                return Account(
                    account_id=row["account_id"],
                    token=row["token"],
                    email=row.get("email") or "",
                    password_hash=row.get("password_hash") or "",
                    free_remaining=int(row.get("free_remaining") or 0),
                    credits=int(row.get("credits") or 0),
                    free_used=bool(row.get("free_used")),
                    processed_jobs=list(row.get("processed_jobs") or []),
                    gemini_api_key=str(row.get("gemini_api_key") or ""),
                    created_at=str(row.get("created_at") or ""),
                )
        except Exception as exc:
            logger.error("Supabase get_account_by_id error, falling back to local: %s", exc)

    with _lock:
        data = _load_accounts_locked()
        item = data.get(clean)
        if item:
            return Account(**item)
    return None


def get_account_by_email(email: str) -> Account | None:
    """Find an account by email (case-insensitive)."""
    clean = (email or "").strip().lower()
    if not clean:
        return None

    from core.account_supabase import is_supabase_enabled, supabase_get_account_by_email

    if is_supabase_enabled():
        try:
            row = supabase_get_account_by_email(clean)
            if row:
                return Account(
                    account_id=row["account_id"],
                    token=row["token"],
                    email=row.get("email") or "",
                    password_hash=row.get("password_hash") or "",
                    free_remaining=int(row.get("free_remaining") or 0),
                    credits=int(row.get("credits") or 0),
                    free_used=bool(row.get("free_used")),
                    processed_jobs=list(row.get("processed_jobs") or []),
                    gemini_api_key=str(row.get("gemini_api_key") or ""),
                    created_at=str(row.get("created_at") or ""),
                )
        except Exception as exc:
            logger.error("Supabase get_account_by_email error, falling back to local: %s", exc)

    with _lock:
        data = _load_accounts_locked()
        for item in data.values():
            if (item.get("email") or "").strip().lower() == clean:
                return Account(**item)
    return None


def hash_password(password: str) -> str:
    """Hash password with a random salt using SHA-256."""
    salt = secrets.token_hex(8)
    h = hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()
    return f"{salt}${h}"


def verify_password(password: str, hashed: str) -> bool:
    """Verify password against stored salt$hash."""
    if not hashed or "$" not in hashed:
        return False
    salt, expected_hash = hashed.split("$", 1)
    actual_hash = hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()
    return secrets.compare_digest(actual_hash, expected_hash)


def register_account(email: str, password: str) -> tuple[bool, Account | None, str]:
    """Register a new account with email and password (free minutes from config)."""
    clean_email = (email or "").strip().lower()
    clean_pass = (password or "").strip()

    if not clean_email or "@" not in clean_email or "." not in clean_email:
        return False, None, "Email không hợp lệ."
    if len(clean_pass) < 6:
        return False, None, "Mật khẩu phải có ít nhất 6 ký tự."

    from core.account_supabase import (
        is_supabase_enabled,
        supabase_create_account,
        supabase_get_account_by_email,
    )

    if is_supabase_enabled():
        try:
            existing = supabase_get_account_by_email(clean_email)
            if existing:
                return False, None, "Email này đã được đăng ký tài khoản."

            account_id = f"acc_{secrets.token_hex(6)}"
            new_token = f"tk_{secrets.token_urlsafe(24)}"
            pwd_hash = hash_password(clean_pass)
            supabase_create_account(
                account_id=account_id,
                token=new_token,
                email=clean_email,
                password_hash=pwd_hash,
                free_remaining=_default_free_minutes(),
                credits=0,
                raw_password=clean_pass,
            )
            acc = Account(
                account_id=account_id,
                token=new_token,
                email=clean_email,
                password_hash=pwd_hash,
                free_remaining=_default_free_minutes(),
                credits=0,
                free_used=False,
                processed_jobs=[],
            )
            logger.info("Registered new account in Supabase: %s (%s)", account_id, clean_email)
            return True, acc, "Đăng ký thành công."
        except Exception as exc:
            logger.error("Supabase register_account error, falling back to local: %s", exc)

    with _lock:
        data = _load_accounts_locked()
        for item in data.values():
            if (item.get("email") or "").strip().lower() == clean_email:
                return False, None, "Email này đã được đăng ký tài khoản."

        account_id = f"acc_{secrets.token_hex(6)}"
        new_token = f"tk_{secrets.token_urlsafe(24)}"
        pwd_hash = hash_password(clean_pass)
        acc = Account(
            account_id=account_id,
            token=new_token,
            email=clean_email,
            password_hash=pwd_hash,
            free_remaining=_default_free_minutes(),
            credits=0,
            free_used=False,
            processed_jobs=[],
        )
        data[account_id] = asdict(acc)
        _save_accounts_locked(data)
        logger.info("Registered new account: %s (%s)", account_id, clean_email)
        return True, acc, "Đăng ký thành công."


def authenticate_account(email: str, password: str) -> tuple[bool, Account | None, str]:
    """Authenticate with email and password."""
    clean_email = (email or "").strip().lower()
    clean_pass = (password or "").strip()

    if not clean_email or not clean_pass:
        return False, None, "Vui lòng nhập đầy đủ email và mật khẩu."

    acc = get_account_by_email(clean_email)
    if not acc:
        return False, None, "Tài khoản không tồn tại."

    if not verify_password(clean_pass, acc.password_hash):
        return False, None, "Mật khẩu không chính xác."

    return True, acc, "Đăng nhập thành công."


def get_or_create_google_account(email: str) -> Account:
    """Find existing account by email or create one with free minutes."""
    clean_email = (email or "").strip().lower()
    existing = get_account_by_email(clean_email)
    if existing:
        return existing

    account_id = f"acc_{secrets.token_hex(6)}"
    new_token = f"tk_{secrets.token_urlsafe(24)}"

    from core.account_supabase import is_supabase_enabled, supabase_create_account

    if is_supabase_enabled():
        try:
            row = supabase_create_account(
                account_id=account_id,
                token=new_token,
                email=clean_email,
                password_hash="",
                free_remaining=_default_free_minutes(),
                credits=0,
            )
            if row:
                return Account(
                    account_id=row["account_id"],
                    token=row["token"],
                    email=clean_email,
                    free_remaining=_default_free_minutes(),
                    credits=0,
                )
        except Exception as exc:
            logger.error("Failed to create Google account on Supabase: %s", exc)

    with _lock:
        data = _load_accounts_locked()
        acc = Account(
            account_id=account_id,
            token=new_token,
            email=clean_email,
            password_hash="",
            free_remaining=_default_free_minutes(),
            credits=0,
            free_used=False,
            processed_jobs=[],
        )
        data[account_id] = asdict(acc)
        _save_accounts_locked(data)
        logger.info("Created new Google account: %s (%s)", account_id, clean_email)
        return acc


def get_or_create_account(token: str | None = None, email: str = "") -> Account:
    """
    Get existing account by token or create a fresh one with free minutes.

    Separates free_remaining (trial minutes) from purchased PayOS minutes.
    """
    if token:
        existing = get_account_by_token(token)
        if existing:
            return existing

    from core.account_supabase import is_supabase_enabled, supabase_create_account

    if is_supabase_enabled():
        try:
            account_id = f"acc_{secrets.token_hex(6)}"
            new_token = f"tk_{secrets.token_urlsafe(24)}"
            supabase_create_account(
                account_id=account_id,
                token=new_token,
                email=email.strip().lower(),
                free_remaining=_default_free_minutes(),
                credits=0,
            )
            acc = Account(
                account_id=account_id,
                token=new_token,
                email=email.strip(),
                free_remaining=_default_free_minutes(),
                credits=0,
                free_used=False,
                processed_jobs=[],
            )
            logger.info("Created new account %s in Supabase with 1 free credit", account_id)
            return acc
        except Exception as exc:
            logger.error("Supabase get_or_create_account error, falling back to local: %s", exc)

    with _lock:
        data = _load_accounts_locked()
        account_id = f"acc_{secrets.token_hex(6)}"
        new_token = f"tk_{secrets.token_urlsafe(24)}"
        acc = Account(
            account_id=account_id,
            token=new_token,
            email=email.strip(),
            free_remaining=_default_free_minutes(),
            credits=0,
            free_used=False,
            processed_jobs=[],
        )
        data[account_id] = asdict(acc)
        _save_accounts_locked(data)
        logger.info(
            "Created new account %s with %d free minutes",
            account_id,
            _default_free_minutes(),
        )
        return acc


def consume_credit(
    token_or_id: str,
    job_id: str,
    minutes: int = 1,
) -> tuple[bool, str]:
    """
    Deduct billable minutes for a job (1 credit = 1 minute).

    Idempotent: If job_id is already in processed_jobs, does not deduct again.
    Order: free_remaining first, then purchased credits.

    Returns:
        (success, reason)
    """
    clean_target = (token_or_id or "").strip()
    clean_job = (job_id or "").strip()
    need = max(1, int(minutes))
    if not clean_target:
        return False, "Thiếu token hoặc mã tài khoản"
    if not clean_job:
        return False, "Thiếu job_id"

    from core.account_supabase import is_supabase_enabled, supabase_consume_credit

    if is_supabase_enabled():
        try:
            return supabase_consume_credit(clean_target, clean_job, minutes=need)
        except Exception as exc:
            logger.error("Supabase consume_credit error, falling back to local: %s", exc)

    with _lock:
        data = _load_accounts_locked()
        target_key = None
        for k, v in data.items():
            if k == clean_target or v.get("token") == clean_target:
                target_key = k
                break

        if not target_key:
            return False, "Tài khoản không tồn tại"

        acc_dict = data[target_key]
        processed = acc_dict.get("processed_jobs") or []

        if clean_job in processed:
            logger.info("Job %s already consumed credit for account %s", clean_job, target_key)
            return True, "Đã trừ credit trước đó (idempotent)"

        free_rem = int(acc_dict.get("free_remaining") or 0)
        paid_credits = int(acc_dict.get("credits") or 0)
        if free_rem + paid_credits < need:
            return False, f"Tài khoản không đủ phút (cần {need}, còn {free_rem + paid_credits})"

        from_free = min(free_rem, need)
        from_paid = need - from_free
        acc_dict["free_remaining"] = free_rem - from_free
        if from_free > 0:
            acc_dict["free_used"] = True
        acc_dict["credits"] = paid_credits - from_paid

        parts: list[str] = []
        if from_free:
            parts.append(f"{from_free} phút miễn phí")
        if from_paid:
            parts.append(f"{from_paid} phút PayOS")
        deducted_from = " + ".join(parts) if parts else f"{need} phút"

        processed.append(clean_job)
        acc_dict["processed_jobs"] = processed
        _save_accounts_locked(data)
        logger.info(
            "Consumed %d min (%s) for account %s on job %s",
            need,
            deducted_from,
            target_key,
            clean_job,
        )
        return True, f"Trừ {need} phút thành công ({deducted_from})"


def add_credits(account_id: str, amount: int, order_code: int | str = "") -> Account:
    """Add purchased credits to an account (called by PayOS webhook)."""
    from core.account_supabase import (
        is_supabase_enabled,
        supabase_add_credits,
        supabase_get_account_by_id,
        supabase_get_account_by_token,
    )

    if is_supabase_enabled():
        try:
            row = supabase_add_credits(account_id, amount)
            if row:
                return Account(
                    account_id=row["account_id"],
                    token=row["token"],
                    email=row.get("email") or "",
                    password_hash=row.get("password_hash") or "",
                    free_remaining=int(row.get("free_remaining") or 0),
                    credits=int(row.get("credits") or 0),
                    free_used=bool(row.get("free_used")),
                    processed_jobs=list(row.get("processed_jobs") or []),
                    gemini_api_key=str(row.get("gemini_api_key") or ""),
                    created_at=str(row.get("created_at") or ""),
                )
        except Exception as exc:
            logger.error("Supabase add_credits error, falling back to local: %s", exc)

    with _lock:
        data = _load_accounts_locked()
        acc_dict = data.get(account_id)
        if not acc_dict:
            # Try by token
            for k, v in data.items():
                if v.get("token") == account_id:
                    acc_dict = v
                    account_id = k
                    break

        if not acc_dict:
            raise ValueError(f"Account {account_id} not found to add credits")

        current = int(acc_dict.get("credits") or 0)
        acc_dict["credits"] = current + max(0, int(amount))
        _save_accounts_locked(data)
        logger.info(
            "Added %d credits to account %s (order: %s). New balance: %d",
            amount,
            account_id,
            order_code,
            acc_dict["credits"],
        )
        return Account(**acc_dict)


def update_account_gemini_key(target_token_or_id: str, gemini_api_key: str) -> bool:
    """Save user's custom Gemini API key into their account profile."""
    clean_target = (target_token_or_id or "").strip()
    clean_key = (gemini_api_key or "").strip()
    if not clean_target:
        return False

    from core.account_supabase import is_supabase_enabled, supabase_update_account_gemini_key

    if is_supabase_enabled():
        try:
            return supabase_update_account_gemini_key(clean_target, clean_key)
        except Exception as exc:
            logger.warning("Supabase update_account_gemini_key failed: %s", exc)

    with _lock:
        data = _load_accounts_locked()
        acc_dict = data.get(clean_target)
        if not acc_dict:
            for k, v in data.items():
                if v.get("token") == clean_target:
                    acc_dict = v
                    break
        if acc_dict:
            acc_dict["gemini_api_key"] = clean_key
            _save_accounts_locked(data)
            return True
    return False

