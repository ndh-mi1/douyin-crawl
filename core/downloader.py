"""Video input sources (local file + direct HTTP(S) media URL)."""

from __future__ import annotations

import logging
import re
import shutil
import ssl
from abc import ABC, abstractmethod
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

import config
from config import SUPPORTED_VIDEO_EXTENSIONS
from core.errors import VideoInputError
from core.ffmpeg_utils import require_ffmpeg

logger = logging.getLogger(__name__)

# Soft size cap for URL downloads (same order as web UI upload).
MAX_URL_DOWNLOAD_BYTES = 500 * 1024 * 1024

# Platform / watch-page hosts that typically need scraping or anti-bot tooling.
# We only support *direct* media URLs the user already has (CDN .mp4, etc.).
_BLOCKED_HOST_SUFFIXES = (
    "tiktok.com",
    "youtube.com",
    "youtu.be",
    "bilibili.com",
    "b23.tv",
    "facebook.com",
    "fb.watch",
    "instagram.com",
    "twitter.com",
    "x.com",
    "vimeo.com",
)


class VideoSource(ABC):
    """Obtain a local video path from some source identifier."""

    @abstractmethod
    def obtain(self, source: str, output_path: str) -> str:
        """Resolve `source` into a readable local video file at/near `output_path`."""


def validate_video_input(
    video_path: str | Path,
    *,
    check_ffmpeg: bool = True,
    check_duration: bool = True,
    max_duration_s: float | None = None,
) -> Path:
    """
    Validate a local video file for processing.

    Checks:
    - path exists and is a file
    - extension is supported
    - file is readable and non-empty
    - FFmpeg is available (optional, default True)
    - Duration is under limit (optional, default True when check_ffmpeg is True)
    """
    path = Path(video_path).expanduser()

    if not path.exists():
        raise VideoInputError(f"Video file does not exist: {path}")

    if not path.is_file():
        raise VideoInputError(f"Path is not a file: {path}")

    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_VIDEO_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_VIDEO_EXTENSIONS))
        raise VideoInputError(
            f"Unsupported video extension '{suffix or '(none)'}'. Supported: {supported}"
        )

    try:
        with path.open("rb") as handle:
            probe = handle.read(1)
    except OSError as exc:
        raise VideoInputError(f"Video file is not readable: {path} ({exc})") from exc

    if not probe:
        raise VideoInputError(f"Video file is empty: {path}")

    if path.stat().st_size <= 0:
        raise VideoInputError(f"Video file is empty: {path}")

    if check_ffmpeg:
        require_ffmpeg()
        if check_duration:
            limit = (
                config.MAX_VIDEO_DURATION_S
                if max_duration_s is None
                else float(max_duration_s)
            )
            if limit > 0:
                from core.ffmpeg_utils import get_media_duration

                try:
                    dur = get_media_duration(path)
                    if dur > limit:
                        raise VideoInputError(
                            f"Video dài {dur:.1f}s, vượt quá giới hạn {limit:.0f}s "
                            f"(tối đa {int(limit // 60)} phút). Vui lòng chọn video ngắn hơn.",
                            stage="validate_input",
                        )
                except VideoInputError:
                    raise
                except Exception as exc:
                    logger.debug("Could not probe duration for %s: %s", path, exc)

    return path.resolve()



class LocalFileSource(VideoSource):
    """Use an existing local video file (no network)."""

    def obtain(self, source: str, output_path: str) -> str:
        validated = validate_video_input(source, check_ffmpeg=True)
        destination = Path(output_path).expanduser()

        if destination.exists() and destination.resolve() == validated:
            return str(validated)

        if destination.exists() and destination.is_dir():
            raise VideoInputError(
                f"output_path must be a file path, not a directory: {destination}"
            )

        destination.parent.mkdir(parents=True, exist_ok=True)

        if destination.exists() and destination.resolve() != validated:
            # Avoid silently clobbering an unrelated existing file.
            raise VideoInputError(
                f"Refusing to overwrite existing file: {destination.resolve()}"
            )

        if destination.resolve() != validated:
            shutil.copy2(validated, destination)
            return str(destination.resolve())

        return str(validated)


def is_http_url(value: str) -> bool:
    raw = (value or "").strip()
    parsed = urlparse(raw)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _host_blocked(hostname: str) -> bool:
    host = (hostname or "").lower().rstrip(".")
    if not host:
        return True
    for suffix in _BLOCKED_HOST_SUFFIXES:
        if host == suffix or host.endswith("." + suffix):
            return True
    return False


def _guess_extension(url: str, content_type: str | None) -> str:
    path = unquote(urlparse(url).path or "")
    suffix = Path(path).suffix.lower()
    if suffix in SUPPORTED_VIDEO_EXTENSIONS:
        return suffix
    ctype = (content_type or "").split(";")[0].strip().lower()
    mapping = {
        "video/mp4": ".mp4",
        "video/webm": ".webm",
        "video/quicktime": ".mov",
        "video/x-matroska": ".mkv",
    }
    if ctype in mapping:
        return mapping[ctype]
    return ""


def _safe_download_name(url: str, ext: str) -> str:
    path = unquote(urlparse(url).path or "")
    stem = Path(path).stem or "download"
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._") or "download"
    return f"{stem[:80]}{ext}"


class DirectUrlSource(VideoSource):
    """
    Download a **direct** HTTP(S) media file the user already has a URL for.

    Douyin watch/channel URLs belong to ``core.douyin_source`` (not this class).
    Other platform watch pages remain refused here.
    """

    def __init__(
        self,
        *,
        timeout_s: float = 60.0,
        max_bytes: int = MAX_URL_DOWNLOAD_BYTES,
        opener=None,
    ) -> None:
        self.timeout_s = float(timeout_s)
        self.max_bytes = int(max_bytes)
        self._opener = opener  # injectable for tests

    def obtain(self, source: str, output_path: str) -> str:
        url = (source or "").strip()
        if not is_http_url(url):
            raise VideoInputError(
                f"Not an HTTP(S) URL: {source!r}",
                stage="url_source",
            )
        parsed = urlparse(url)
        host = parsed.hostname or ""
        if _host_blocked(host):
            raise VideoInputError(
                f"Refusing platform/watch-page host '{host}'. "
                "For Douyin use a douyin.com URL (routed to Douyin Source). "
                "Otherwise use a local file or a direct media URL (e.g. …/clip.mp4).",
                stage="url_source",
            )

        destination = Path(output_path).expanduser()
        if destination.exists() and destination.is_dir():
            raise VideoInputError(
                f"output_path must be a file path, not a directory: {destination}",
                stage="url_source",
            )
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise VideoInputError(
                f"Refusing to overwrite existing file: {destination.resolve()}",
                stage="url_source",
            )

        request = Request(
            url,
            headers={
                "User-Agent": "douyin-local-vi/0.1 (direct media fetch; user-authorized)",
                "Accept": "video/*,application/octet-stream,*/*",
            },
            method="GET",
        )
        open_fn = self._opener or urlopen
        try:
            ctx = ssl.create_default_context()
            response = open_fn(request, timeout=self.timeout_s, context=ctx)
        except TypeError:
            try:
                response = open_fn(request, timeout=self.timeout_s)
            except Exception as exc:  # noqa: BLE001
                raise VideoInputError(
                    f"URL download failed: {exc}",
                    stage="url_source",
                ) from exc
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise VideoInputError(
                f"URL download failed: {exc}",
                stage="url_source",
            ) from exc

        try:
            with response:
                headers = getattr(response, "headers", None)
                content_type = None
                if headers is not None:
                    content_type = headers.get("Content-Type")
                ext = _guess_extension(url, content_type)
                if not ext:
                    raise VideoInputError(
                        "URL does not look like a direct video file "
                        f"(path extension / Content-Type={content_type!r}). "
                        "Provide a direct .mp4/.webm/.mov/.mkv link or a local file.",
                        stage="url_source",
                    )
                if destination.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS:
                    destination = destination.with_suffix(ext)

                written = 0
                with destination.open("wb") as handle:
                    while True:
                        chunk = response.read(1024 * 256)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > self.max_bytes:
                            handle.close()
                            destination.unlink(missing_ok=True)
                            raise VideoInputError(
                                f"URL download exceeds {self.max_bytes} bytes",
                                stage="url_source",
                            )
                        handle.write(chunk)
        except VideoInputError:
            raise
        except Exception as exc:  # noqa: BLE001
            destination.unlink(missing_ok=True)
            raise VideoInputError(
                f"URL download failed while writing file: {exc}",
                stage="url_source",
            ) from exc

        logger.info("Downloaded direct media URL → %s (%s bytes)", destination, written)
        return str(validate_video_input(destination, check_ffmpeg=True))


def resolve_to_local_video(
    source: str | Path,
    *,
    download_dir: str | Path | None = None,
    douyin_limit: int = 1,
    douyin_force: bool = False,
) -> Path:
    """
    Resolve a local path, Douyin URL, or direct HTTP(S) media URL to one file.

    Douyin **account** URLs with multiple videos should use
    ``resolve_input_sources`` instead (or ``ingest_douyin_url``).
    """
    from core.douyin_source import ingest_douyin_url, is_douyin_url

    raw = str(source).strip()
    if is_douyin_url(raw):
        base = Path(download_dir) if download_dir else (config.TEMP_DIR / "douyin")
        results = ingest_douyin_url(
            raw,
            limit=max(1, int(douyin_limit)),
            out_dir=base,
            force=bool(douyin_force),
        )
        return results[0].local_path
    if is_http_url(raw):
        base = Path(download_dir) if download_dir else (config.TEMP_DIR / "downloads")
        base.mkdir(parents=True, exist_ok=True)
        dest = base / _safe_download_name(raw, ".mp4")
        if dest.exists():
            dest.unlink()
        return Path(DirectUrlSource().obtain(raw, str(dest)))
    return validate_video_input(raw, check_ffmpeg=True)


def resolve_input_sources(
    source: str | Path,
    *,
    download_dir: str | Path | None = None,
    douyin_limit: int = 4,
    douyin_force: bool = False,
) -> list[Path]:
    """Resolve one CLI/UI input into one or more local video paths."""
    from core.douyin_source import ingest_douyin_url, is_douyin_url

    raw = str(source).strip()
    if is_douyin_url(raw):
        base = Path(download_dir) if download_dir else (config.TEMP_DIR / "douyin")
        results = ingest_douyin_url(
            raw,
            limit=max(1, int(douyin_limit)),
            out_dir=base,
            force=bool(douyin_force),
        )
        return [item.local_path for item in results]
    return [
        resolve_to_local_video(
            raw,
            download_dir=download_dir,
            douyin_limit=1,
            douyin_force=douyin_force,
        )
    ]
