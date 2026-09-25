"""yt-dlp-backed Douyin media acquisition + listing."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import config
from core.douyin_source.strategies.base import MediaAcquisitionStrategy
from core.douyin_source.types import AcquireResult, DouyinVideoMeta
from core.downloader import validate_video_input
from core.errors import DouyinSourceError

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT_S = 600

_COOKIES_HINT = (
    "Douyin cần cookies. Edge/Chrome thường KHÓ đọc trực tiếp (khóa DB / mã hóa).\n"
    "  Cách ổn định:\n"
    "  A) Chạy:  powershell -File scripts\\export_douyin_cookies.ps1\n"
    "     (đăng nhập Douyin trên Edge → đóng hết Edge → script ghi temp\\douyin_cookies.txt)\n"
    "  B) Hoặc cài extension Edge “Get cookies.txt LOCALLY”, mở douyin.com đã login,\n"
    f"     export Netscape → lưu {config.TEMP_DIR / 'douyin_cookies.txt'}\n"
    "  Không commit file cookies. Xóa khi xong nếu muốn."
)


def find_yt_dlp() -> list[str]:
    """Return argv prefix to invoke yt-dlp."""
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    return [sys.executable, "-m", "yt_dlp"]


def resolve_cookies_file() -> Path | None:
    """Return cookies.txt path from env or default temp file if it exists."""
    raw = (config.DOUYIN_COOKIES_FILE or os.getenv("DOUYIN_COOKIES_FILE") or "").strip()
    if raw:
        path = Path(raw).expanduser()
        if not path.is_file():
            raise DouyinSourceError(f"DOUYIN_COOKIES_FILE set but file missing: {path}")
        return path.resolve()
    # Windows "Hide extensions" often saves as douyin_cookies.txt.txt
    for name in ("douyin_cookies.txt", "douyin_cookies.txt.txt"):
        candidate = config.TEMP_DIR / name
        if candidate.is_file() and candidate.stat().st_size > 0:
            return candidate.resolve()
    return None


def cookies_env_present() -> str:
    """Which cookie secret is set (name only — never the value)."""
    if (os.getenv("DOUYIN_COOKIES_CONTENT") or "").strip():
        return "content"
    if (os.getenv("DOUYIN_COOKIES_GZ_B64") or "").strip():
        return "gz_b64"
    if (os.getenv("DOUYIN_COOKIES_B64") or "").strip():
        return "b64"
    for i in range(1, 21):
        if (os.getenv(f"DOUYIN_COOKIES_B64_{i}") or os.getenv(f"DOUYIN_COOKIES_B64_PART{i}") or "").strip():
            return "b64_parts"
    if (config.DOUYIN_COOKIES_FILE or os.getenv("DOUYIN_COOKIES_FILE") or "").strip():
        return "file_path"
    return "none"


def _clean_b64(value: str) -> str:
    text = (value or "").strip().strip('"').strip("'")
    return "".join(text.split())  # drop whitespace / newlines / CR


def _decode_cookie_payload(data: bytes) -> str:
    """Decode raw or gzip-compressed Netscape cookies bytes to text."""
    import gzip

    if len(data) >= 2 and data[0] == 0x1F and data[1] == 0x8B:
        data = gzip.decompress(data)
    return data.decode("utf-8", errors="strict")


def bootstrap_cookies_from_env() -> Path | None:
    """
    Materialize Netscape cookies on disk from Render/Vercel-style secrets.

    Supports (first match wins):
    - ``DOUYIN_COOKIES_CONTENT`` — raw Netscape ``cookies.txt`` body
    - ``DOUYIN_COOKIES_GZ_B64`` — gzip(cookies) then base64 (~½ size, easier to paste)
    - ``DOUYIN_COOKIES_B64`` — cookies body, base64-encoded
      (also accepts gzip bytes if the GZ string was pasted into this name by mistake)
    - ``DOUYIN_COOKIES_B64_1`` + ``_2`` + … — same B64 split into short chunks
      (join in order; use when the dashboard truncates long pastes)

    Writes to ``temp/douyin_cookies.txt`` so ``resolve_cookies_file()`` picks it up.
    Does nothing when all env vars are empty (local file / DOUYIN_COOKIES_FILE win).
    """
    import base64

    raw = (os.getenv("DOUYIN_COOKIES_CONTENT") or "").strip()
    if not raw:
        gz_b64 = _clean_b64(os.getenv("DOUYIN_COOKIES_GZ_B64") or "")
        if gz_b64:
            try:
                raw = _decode_cookie_payload(base64.b64decode(gz_b64))
            except Exception as exc:
                raise DouyinSourceError(
                    f"DOUYIN_COOKIES_GZ_B64 không giải mã được: {exc}"
                ) from exc

    if not raw:
        b64 = _clean_b64(os.getenv("DOUYIN_COOKIES_B64") or "")
        if not b64:
            chunks: list[str] = []
            for i in range(1, 21):
                part = _clean_b64(
                    os.getenv(f"DOUYIN_COOKIES_B64_{i}")
                    or os.getenv(f"DOUYIN_COOKIES_B64_PART{i}")
                    or ""
                )
                if part:
                    chunks.append(part)
            if chunks:
                b64 = "".join(chunks)
        if b64:
            try:
                # Allow accidental trailing junk like "OK" from a bad paste.
                pad = (-len(b64)) % 4
                if pad:
                    b64 += "=" * pad
                # Accept both plain Netscape B64 and GZ-B64 pasted into the wrong key.
                raw = _decode_cookie_payload(base64.b64decode(b64))
            except Exception as exc:
                raise DouyinSourceError(
                    f"DOUYIN_COOKIES_B64 không giải mã được: {exc}"
                ) from exc
    if not raw:
        return resolve_cookies_file()

    # Netscape files usually start with a comment or a tab-separated domain line.
    looks_netscape = (
        raw.lstrip().startswith("#")
        or "\t" in raw.splitlines()[0]
        or any(line.startswith(".") and "\t" in line for line in raw.splitlines()[:20])
    )
    if not looks_netscape:
        raise DouyinSourceError(
            "DOUYIN_COOKIES_CONTENT/B64 không giống file Netscape cookies.txt."
        )

    config.TEMP_DIR.mkdir(parents=True, exist_ok=True)
    dest = config.TEMP_DIR / "douyin_cookies.txt"
    dest.write_text(raw if raw.endswith("\n") else raw + "\n", encoding="utf-8")
    logger.info("Bootstrapped Douyin cookies → %s (%d bytes)", dest, dest.stat().st_size)
    return dest.resolve()


def ensure_cookies_file() -> Path | None:
    """Bootstrap from env if needed, then return the cookies path (if any)."""
    try:
        boot = bootstrap_cookies_from_env()
        if boot is not None:
            return boot
    except DouyinSourceError:
        raise
    return resolve_cookies_file()


def _cookies_args() -> list[str]:
    """
    Cookie argv for yt-dlp.

    Prefer cookies **file** only (XOR). Do not also pass ``--cookies-from-browser``
    when a file exists — Edge/Chrome live DB often fails on Windows.
    """
    cookie_file = resolve_cookies_file()
    if cookie_file is not None:
        return ["--cookies", str(cookie_file)]

    browser = (
        config.DOUYIN_COOKIES_FROM_BROWSER
        or os.getenv("DOUYIN_COOKIES_FROM_BROWSER")
        or ""
    ).strip()
    if browser:
        return ["--cookies-from-browser", browser]
    return []


def _format_yt_dlp_failure(action: str, detail: str) -> str:
    text = (detail or "").strip()
    low = text.lower()
    cookies_needed = (
        "fresh cookies" in low
        or "cookies are needed" in low
        or ("cookie" in low and "needed" in low)
        or "could not copy chrome cookie database" in low
        or "cookie database" in low
    )
    head = f"yt-dlp failed to {action}"
    body = f"{head}: {text[:700]}" if text else head
    if cookies_needed or not _cookies_args():
        body = f"{body}\n{_COOKIES_HINT}"
    return body


def _run_yt_dlp(
    args: list[str],
    *,
    timeout_s: float = _DEFAULT_TIMEOUT_S,
) -> subprocess.CompletedProcess[str]:
    cmd = find_yt_dlp() + _cookies_args() + args
    # Avoid logging full cookie path noise; still log that cookies are on.
    cookie_note = " (+cookies)" if _cookies_args() else " (no cookies)"
    logger.info("yt-dlp%s: %s", cookie_note, " ".join(find_yt_dlp() + args))
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout_s,
            shell=False,
        )
    except FileNotFoundError as exc:
        raise DouyinSourceError(
            "yt-dlp not found. Install with: pip install yt-dlp"
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise DouyinSourceError("yt-dlp timed out") from exc


def extract_flat_entries(url: str, *, limit: int) -> list[DouyinVideoMeta]:
    """
    List entries under a Douyin URL (playlist / user) without downloading.

    Uses ``--flat-playlist -J``. Falls back to a single synthetic meta if
    JSON is a lone video object.
    """
    limit = max(1, int(limit))
    result = _run_yt_dlp(
        [
            "--flat-playlist",
            "--skip-download",
            "-J",
            "--playlist-end",
            str(limit),
            url,
        ],
        timeout_s=180,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        raise DouyinSourceError(_format_yt_dlp_failure("list Douyin entries", detail))
    try:
        payload = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise DouyinSourceError(f"yt-dlp returned invalid JSON: {exc}") from exc

    entries = payload.get("entries")
    metas: list[DouyinVideoMeta] = []
    if isinstance(entries, list):
        for item in entries:
            if not isinstance(item, dict):
                continue
            meta = _meta_from_info(item, fallback_url=url)
            if meta is not None:
                metas.append(meta)
            if len(metas) >= limit:
                break
        return metas

    # Single video JSON
    meta = _meta_from_info(payload, fallback_url=url)
    if meta is None:
        raise DouyinSourceError("yt-dlp listing produced no video entries")
    return [meta]


def _meta_from_info(
    info: dict,
    *,
    fallback_url: str,
) -> DouyinVideoMeta | None:
    vid = str(info.get("id") or info.get("display_id") or "").strip()
    webpage = (
        str(info.get("webpage_url") or info.get("url") or fallback_url).strip()
    )
    if not vid and not webpage:
        return None
    if not vid:
        m = re.search(r"(\d{8,})", webpage)
        vid = m.group(1) if m else webpage
    duration = info.get("duration")
    try:
        duration_s = float(duration) if duration is not None else None
    except (TypeError, ValueError):
        duration_s = None
    title = info.get("title")
    return DouyinVideoMeta(
        video_id=vid,
        webpage_url=webpage if webpage.startswith("http") else fallback_url,
        title=str(title) if title else None,
        duration_s=duration_s,
        uploader_id=(
            str(info.get("uploader_id") or info.get("channel_id") or "")
            or None
        ),
        thumbnail=str(info.get("thumbnail") or "") or None,
    )


class YtDlpStrategy(MediaAcquisitionStrategy):
    """Acquire one Douyin video via yt-dlp into ``work_dir``."""

    name = "ytdlp"

    def __init__(self, *, timeout_s: float = _DEFAULT_TIMEOUT_S) -> None:
        self.timeout_s = float(timeout_s)

    def acquire(
        self,
        meta: DouyinVideoMeta,
        *,
        work_dir: Path,
    ) -> AcquireResult:
        work_dir = Path(work_dir).expanduser()
        work_dir.mkdir(parents=True, exist_ok=True)
        outtmpl = str((work_dir / "%(id)s.%(ext)s").resolve())
        url = meta.webpage_url or meta.video_id
        result = _run_yt_dlp(
            [
                "-f",
                "bv*+ba/b",
                "--merge-output-format",
                "mp4",
                "-o",
                outtmpl,
                "--no-playlist",
                url,
            ],
            timeout_s=self.timeout_s,
        )
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "").strip()
            low = detail.lower()
            if "unsupported url" in low and "/note/" in low:
                raise DouyinSourceError(
                    "Link Douyin này là bài NOTE (ảnh/chữ), không phải video. "
                    "Hãy chọn link có /video/... để dịch & lồng tiếng."
                )

            try:
                from core.douyin_source.strategies.browser import (
                    BrowserAcquisitionStrategy,
                    browser_available,
                )

                if browser_available():
                    logger.warning(
                        "yt-dlp failed on %s (%s). Falling back to browser acquisition...",
                        url,
                        detail[:180],
                    )
                    return BrowserAcquisitionStrategy(timeout_s=self.timeout_s).acquire(
                        meta, work_dir=work_dir
                    )
            except DouyinSourceError:
                raise
            except Exception as b_exc:
                logger.warning("Browser fallback failed: %s", b_exc)

            raise DouyinSourceError(
                _format_yt_dlp_failure(f"download {url!r}", detail)
            )

        candidates = sorted(
            [
                p
                for p in work_dir.iterdir()
                if p.is_file()
                and p.suffix.lower() in {".mp4", ".webm", ".mkv", ".mov"}
            ],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if not candidates:
            raise DouyinSourceError(
                f"yt-dlp reported success but no video file in {work_dir}"
            )
        local = validate_video_input(candidates[0], check_ffmpeg=True)
        return AcquireResult(meta=meta, local_path=local)
