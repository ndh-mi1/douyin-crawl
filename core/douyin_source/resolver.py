"""Parse Douyin share / video / user URLs."""

from __future__ import annotations

import logging
import re
import urllib.error
import urllib.request
from urllib.parse import parse_qs, unquote, urlparse, urlunparse

from core.douyin_source.types import DouyinAccount, ResolvedTarget
from core.errors import DouyinSourceError

logger = logging.getLogger(__name__)

_DOUYIN_HOST_SUFFIXES = (
    "douyin.com",
    "iesdouyin.com",
)

_VIDEO_PATH_RE = re.compile(
    r"/(?:video|share/video)/(?P<id>\d+)",
    re.IGNORECASE,
)
_NOTE_PATH_RE = re.compile(
    r"/(?:note|share/note)/(?P<id>\d+)",
    re.IGNORECASE,
)
_USER_PATH_RE = re.compile(
    r"/(?:user|share/user)/(?P<id>[A-Za-z0-9_\-=]+)",
    re.IGNORECASE,
)

# Share paste often wraps the real link in Chinese boilerplate + hashtags.
_DOUYIN_URL_IN_TEXT_RE = re.compile(
    r"https?://(?:[\w-]+\.)*(?:douyin\.com|iesdouyin\.com)/[^\s<>\"'，。；、]+",
    re.IGNORECASE,
)
_TRAILING_JUNK_RE = re.compile(r"[.,;:!?）】》」'\"\]}>]+$")

_NOTE_REJECT_MSG = (
    "Link Douyin này là bài NOTE (ảnh/chữ — đường dẫn /note/...), không phải video. "
    "Tool chỉ dịch & lồng tiếng video (/video/...). Hãy chọn một video khác."
)


def is_douyin_host(hostname: str | None) -> bool:
    host = (hostname or "").lower().rstrip(".")
    if not host:
        return False
    for suffix in _DOUYIN_HOST_SUFFIXES:
        if host == suffix or host.endswith("." + suffix):
            return True
    return False


def _clean_candidate(url: str) -> str:
    cleaned = (url or "").strip()
    cleaned = _TRAILING_JUNK_RE.sub("", cleaned)
    return cleaned.rstrip("/")


def _is_clean_douyin_http_url(value: str) -> bool:
    raw = (value or "").strip()
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False
    return is_douyin_host(parsed.hostname)


def extract_douyin_url(text: str) -> str | None:
    """
    Return the first real Douyin HTTP(S) URL from a clean link or share paste.
    """
    raw = (text or "").strip()
    if not raw:
        return None

    if _is_clean_douyin_http_url(raw):
        return _clean_candidate(raw) or raw

    for match in _DOUYIN_URL_IN_TEXT_RE.finditer(raw):
        candidate = _clean_candidate(match.group(0))
        if _is_clean_douyin_http_url(candidate):
            return candidate
        if _is_clean_douyin_http_url(match.group(0).strip()):
            return match.group(0).strip().rstrip(".,;:!?")

    return None


def extract_douyin_urls(text: str) -> list[str]:
    """
    Return all unique real Douyin HTTP(S) URLs from a clean link, multi-line list,
    or share paste, preserving appearance order.
    """
    raw = (text or "").strip()
    if not raw:
        return []

    found: list[str] = []
    seen: set[str] = set()

    for match in _DOUYIN_URL_IN_TEXT_RE.finditer(raw):
        candidate = _clean_candidate(match.group(0))
        if _is_clean_douyin_http_url(candidate):
            url = candidate
        elif _is_clean_douyin_http_url(match.group(0).strip()):
            url = match.group(0).strip().rstrip(".,;:!?")
        else:
            continue

        if url and url not in seen:
            seen.add(url)
            found.append(url)

    if not found and _is_clean_douyin_http_url(raw):
        cleaned = _clean_candidate(raw) or raw
        found.append(cleaned)

    return found


def is_douyin_url(value: str) -> bool:
    """True if ``value`` is (or contains) a Douyin HTTP(S) URL."""
    return extract_douyin_url(value) is not None


def is_douyin_note_url(url: str) -> bool:
    """True when URL path is a Douyin image/text note (not a video)."""
    raw = extract_douyin_url(url) or (url or "").strip()
    path = unquote(urlparse(raw).path or "")
    return bool(_NOTE_PATH_RE.search(path))


def note_to_video_url(url: str) -> str | None:
    """Rewrite /note/ID to /video/ID (notes are often not real videos)."""
    raw = extract_douyin_url(url) or (url or "").strip()
    parsed = urlparse(raw)
    path = unquote(parsed.path or "")
    m = _NOTE_PATH_RE.search(path)
    if not m:
        return None
    new_path = _NOTE_PATH_RE.sub(f"/video/{m.group('id')}", path, count=1)
    return urlunparse(parsed._replace(path=new_path, query=""))


def expand_douyin_url(url: str, *, timeout_s: float = 20.0) -> str:
    """
    Follow redirects for short share hosts (v.douyin.com) to the final page URL.
    """
    extracted = extract_douyin_url(url)
    if not extracted:
        raise DouyinSourceError(
            "No Douyin HTTP(S) URL found "
            "(paste the share text or a https://...douyin.com/... link)."
        )
    parsed = urlparse(extracted)
    host = (parsed.hostname or "").lower()
    if host != "v.douyin.com" and not host.endswith(".v.douyin.com"):
        return extracted

    req = urllib.request.Request(
        extracted,
        method="GET",
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            final = resp.geturl() or extracted
    except urllib.error.HTTPError as exc:
        final = exc.geturl() or extracted
        logger.info("Douyin short-link HTTP %s -> %s", exc.code, final)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not expand short Douyin URL %s: %s", extracted, exc)
        return extracted

    cleaned = _clean_candidate(final) or final
    if is_douyin_url(cleaned):
        return cleaned
    return extracted


def reject_if_note(url: str) -> None:
    """Raise a clear error when the URL is a Douyin note/image post."""
    if is_douyin_note_url(url):
        raise DouyinSourceError(f"{_NOTE_REJECT_MSG} URL: {url}")


def resolve_douyin_url(url: str) -> ResolvedTarget:
    """
    Classify a Douyin URL as a single video or an account/channel page.

    Accepts messy Douyin share paste; extracts the real link first.
    Does not hit the network — parsing only. Call ``expand_douyin_url`` first
    for short ``v.douyin.com`` links.
    """
    extracted = extract_douyin_url(url)
    if not extracted:
        raise DouyinSourceError(
            "No Douyin HTTP(S) URL found "
            "(paste the share text or a https://...douyin.com/... link)."
        )
    raw = extracted
    reject_if_note(raw)

    parsed = urlparse(raw)
    path = unquote(parsed.path or "")
    query = parse_qs(parsed.query or "")

    video_match = _VIDEO_PATH_RE.search(path)
    if video_match:
        vid = video_match.group("id")
        canonical = urlunparse(
            parsed._replace(path=f"/video/{vid}", query="", fragment="")
        )
        return ResolvedTarget(kind="video", raw_url=canonical, video_id=vid)

    for key in ("modal_id", "item_ids", "aweme_id"):
        if key in query and query[key]:
            candidate = re.sub(r"\D+", "", query[key][0])
            if candidate:
                canonical = f"https://www.douyin.com/video/{candidate}"
                return ResolvedTarget(
                    kind="video", raw_url=canonical, video_id=candidate
                )

    user_match = _USER_PATH_RE.search(path)
    if user_match:
        uid = user_match.group("id")
        # Profile links copied from the app carry ?from_tab_name=…&vid=… which
        # opens a video overlay instead of the plain grid; drop the query.
        canonical = urlunparse(
            parsed._replace(path=f"/user/{uid}", query="", fragment="")
        )
        account = DouyinAccount(
            raw_url=canonical,
            sec_uid=uid if uid.startswith("MS4w") or len(uid) > 20 else None,
            unique_id=uid if not (uid.startswith("MS4w") or len(uid) > 20) else None,
            user_id=uid if uid.isdigit() else None,
        )
        return ResolvedTarget(kind="account", raw_url=canonical, account=account)

    at_match = re.search(r"/@(?P<name>[A-Za-z0-9._\-]+)", path)
    if at_match:
        name = at_match.group("name")
        return ResolvedTarget(
            kind="account",
            raw_url=raw,
            account=DouyinAccount(raw_url=raw, unique_id=name),
        )

    return ResolvedTarget(kind="video", raw_url=raw, video_id=None)
