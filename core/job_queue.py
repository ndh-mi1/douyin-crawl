"""Web Job Queue (Concurrency 1) and TTL 24h Cleanup."""

from __future__ import annotations

import logging
import queue
import shutil
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import config
from core.account import consume_credit
from core.pipeline import read_status, write_status

logger = logging.getLogger(__name__)


@dataclass
class QueueItem:
    job_id: str
    runner: Callable[[], None]
    account_token: str | None = None
    enqueued_at: float = field(default_factory=time.time)


class WebJobQueue:
    """A thread-safe FIFO queue with a single background worker."""

    def __init__(self) -> None:
        self._items: list[QueueItem] = []
        self._current: QueueItem | None = None
        self._lock = threading.Lock()
        self._worker_thread: threading.Thread | None = None
        self._running = False
        self._wake_event = threading.Event()

    def start(self) -> None:
        with self._lock:
            if self._running:
                return
            self._running = True
            self._worker_thread = threading.Thread(
                target=self._worker_loop, daemon=True, name="WebJobQueueWorker"
            )
            self._worker_thread.start()
            logger.info("WebJobQueue single worker started.")

    def stop(self) -> None:
        self._running = False
        self._wake_event.set()

    def enqueue(
        self,
        job_id: str,
        runner: Callable[[], None],
        account_token: str | None = None,
    ) -> int:
        """Add job to queue and return 1-based position in queue."""
        item = QueueItem(job_id=job_id, runner=runner, account_token=account_token)
        with self._lock:
            self._items.append(item)
            # Position: 1 if currently idle, else len(items)
            pos = len(self._items) + (1 if self._current else 0)

        self._update_job_queue_status(job_id, pos)
        self._wake_event.set()
        logger.info("Job %s enqueued at position %d", job_id, pos)
        return pos

    def get_queue_info(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            if self._current and self._current.job_id == job_id:
                return {
                    "is_active": True,
                    "position": 0,
                    "total_waiting": len(self._items),
                    "message": "Đang xử lý...",
                }

            for idx, it in enumerate(self._items, start=1):
                if it.job_id == job_id:
                    total = len(self._items) + (1 if self._current else 0)
                    return {
                        "is_active": False,
                        "position": idx + (1 if self._current else 0),
                        "total_waiting": total,
                        "message": f"Đang xếp hàng: vị trí {idx} / {total} job",
                    }

        return {
            "is_active": False,
            "position": -1,
            "total_waiting": len(self._items) + (1 if self._current else 0),
            "message": "Không nằm trong hàng đợi",
        }

    def _update_job_queue_status(self, job_id: str, position: int) -> None:
        status_path = config.JOBS_DIR / job_id / "status.json"
        if not status_path.is_file():
            return
        try:
            status = read_status(status_path)
            status.artifacts = status.artifacts or {}
            status.artifacts["queue_position"] = str(position)
            if status.status == "pending" and status.stage == "queued":
                write_status(status_path, status)
        except Exception as exc:
            logger.debug("Could not update queue position for %s: %s", job_id, exc)

    def _worker_loop(self) -> None:
        while self._running:
            item: QueueItem | None = None
            with self._lock:
                if self._items:
                    item = self._items.pop(0)
                    self._current = item

            if not item:
                self._wake_event.wait(timeout=0.5)
                self._wake_event.clear()
                continue

            # Update queue positions for remaining items
            with self._lock:
                for idx, remaining in enumerate(self._items, start=1):
                    self._update_job_queue_status(remaining.job_id, idx + 1)

            logger.info("WebJobQueue worker processing job %s", item.job_id)
            try:
                item.runner()
            except Exception as exc:
                logger.error("WebJobQueue error running job %s: %s", item.job_id, exc, exc_info=True)
            finally:
                # Deduct minutes if job succeeded (1 credit = 1 minute, ceil)
                if item.account_token:
                    status_path = config.JOBS_DIR / item.job_id / "status.json"
                    if status_path.is_file():
                        try:
                            st = read_status(status_path)
                            if st.status == "done":
                                from core.account import minutes_to_charge

                                dur = None
                                arts = st.artifacts or {}
                                for key in ("duration_s", "source_duration_s", "media_duration_s"):
                                    raw = arts.get(key)
                                    if raw is not None and str(raw).strip() != "":
                                        try:
                                            dur = float(raw)
                                            break
                                        except (TypeError, ValueError):
                                            pass
                                if dur is None and st.input:
                                    try:
                                        from core.ffmpeg_utils import get_media_duration

                                        dur = float(get_media_duration(Path(st.input)))
                                    except Exception:
                                        dur = None
                                charge = minutes_to_charge(dur)
                                ok, reason = consume_credit(
                                    item.account_token, item.job_id, minutes=charge
                                )
                                logger.info(
                                    "Account minute deduction for job %s: %s min → %s (%s)",
                                    item.job_id,
                                    charge,
                                    ok,
                                    reason,
                                )
                        except Exception as exc:
                            logger.warning("Failed to check status for credit deduction: %s", exc)

                with self._lock:
                    self._current = None


# Global queue singleton
web_queue = WebJobQueue()


def cleanup_expired_jobs(max_age_hours: float = 24.0) -> int:
    """
    Delete outputs and job dirs older than max_age_hours.

    Returns:
        Number of cleaned-up jobs.
    """
    cleaned = 0
    now = time.time()
    cutoff_s = max_age_hours * 3600.0

    if not config.JOBS_DIR.is_dir():
        return 0

    for job_dir in list(config.JOBS_DIR.iterdir()):
        if not job_dir.is_dir():
            continue
        status_file = job_dir / "status.json"
        if not status_file.is_file():
            continue

        try:
            st = read_status(status_file)
            mtime = status_file.stat().st_mtime
            age_s = now - mtime
            if age_s > cutoff_s and st.status in ("done", "error"):
                logger.info("Cleaning up expired job %s (age: %.1f hours)", st.job_id, age_s / 3600.0)
                # Remove output files if recorded
                if st.artifacts:
                    out_file = st.artifacts.get("output")
                    if out_file and Path(out_file).is_file():
                        try:
                            Path(out_file).unlink(missing_ok=True)
                        except Exception:
                            pass

                # Remove reels directory if any
                reels_dir = config.OUTPUT_DIR / "reels" / job_dir.name
                if reels_dir.is_dir():
                    shutil.rmtree(reels_dir, ignore_errors=True)

                # Remove job temp dir
                shutil.rmtree(job_dir, ignore_errors=True)
                cleaned += 1
        except Exception as exc:
            logger.warning("Error inspecting job %s for cleanup: %s", job_dir.name, exc)

    return cleaned
