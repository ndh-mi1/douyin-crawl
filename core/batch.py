"""Sequential batch processing over local videos (no DB / queue)."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import config
from core.downloader import resolve_to_local_video
from core.errors import AppError, PipelineError
from core.pipeline import PipelineResult, run_pipeline

logger = logging.getLogger(__name__)

ProgressFn = Callable[[str], None]


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class BatchItemResult:
    source: str
    status: str  # done | error | skipped
    job_id: str | None = None
    output: str | None = None
    error: str | None = None


@dataclass
class BatchResult:
    batch_id: str
    summary_path: Path
    items: list[BatchItemResult] = field(default_factory=list)

    @property
    def ok_count(self) -> int:
        return sum(1 for item in self.items if item.status == "done")

    @property
    def error_count(self) -> int:
        return sum(1 for item in self.items if item.status == "error")

    def to_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "created_at": _utc_now(),
            "ok_count": self.ok_count,
            "error_count": self.error_count,
            "items": [asdict(item) for item in self.items],
        }


def collect_batch_videos(
    *,
    paths: Sequence[str | Path] | None = None,
    batch_dir: str | Path | None = None,
) -> list[Path]:
    """Collect local video paths for batch (non-recursive directory scan)."""
    found: list[Path] = []
    if batch_dir is not None:
        root = Path(batch_dir).expanduser()
        if not root.is_dir():
            raise PipelineError(f"Batch directory not found: {root}")
        for path in sorted(root.iterdir()):
            if path.is_file() and path.suffix.lower() in config.SUPPORTED_VIDEO_EXTENSIONS:
                found.append(path.resolve())
    if paths:
        for raw in paths:
            found.append(Path(raw).expanduser())
    # Deduplicate while preserving order.
    seen: set[str] = set()
    unique: list[Path] = []
    for path in found:
        key = str(path.resolve()) if path.exists() else str(path)
        if key in seen:
            continue
        seen.add(key)
        unique.append(path)
    if not unique:
        raise PipelineError("No videos found for batch.")
    return unique


def run_batch(
    sources: Sequence[str | Path],
    *,
    dub: bool = False,
    keep_music: bool = True,
    replace_audio: bool = False,
    duck_original: bool = False,
    model: str | None = None,
    device: str | None = None,
    jobs_dir: Path | None = None,
    output_dir: Path | None = None,
    progress: ProgressFn | None = None,
    stop_on_error: bool = False,
) -> BatchResult:
    """
    Run ``run_pipeline`` sequentially for each source.

    Each item gets its own job dir. Failures are recorded; by default the batch
    continues. Writes ``temp/batches/<batch_id>/summary.json``.
    """
    config.ensure_directories()
    batch_id = datetime.now(timezone.utc).strftime("batch_%Y%m%d_%H%M%S")
    batch_root = config.TEMP_DIR / "batches" / batch_id
    batch_root.mkdir(parents=True, exist_ok=True)
    summary_path = batch_root / "summary.json"
    out_root = Path(output_dir) if output_dir else config.OUTPUT_DIR
    out_root.mkdir(parents=True, exist_ok=True)

    result = BatchResult(batch_id=batch_id, summary_path=summary_path)
    total = len(sources)

    for index, source in enumerate(sources, start=1):
        label = str(source)
        if progress:
            progress(f"Batch {index}/{total}: {label}")
        logger.info("Batch %s item %s/%s: %s", batch_id, index, total, label)
        item = BatchItemResult(source=label, status="error")
        try:
            local = resolve_to_local_video(
                source,
                download_dir=batch_root / "downloads",
            )
            stem = local.stem
            output_path = out_root / f"{stem}_vi.mp4"
            # Avoid clobbering prior batch outputs with same stem.
            if output_path.exists():
                output_path = out_root / f"{stem}_{batch_id}_{index:02d}_vi.mp4"

            pipeline_result: PipelineResult = run_pipeline(
                local,
                dub=dub,
                keep_music=keep_music,
                replace_audio=replace_audio,
                duck_original=duck_original,
                model=model,
                device=device,
                output_path=output_path,
                jobs_dir=jobs_dir,
            )
            item = BatchItemResult(
                source=label,
                status="done",
                job_id=pipeline_result.job_id,
                output=str(pipeline_result.output),
            )
        except AppError as exc:
            item = BatchItemResult(source=label, status="error", error=str(exc))
            logger.error("Batch item failed: %s", exc)
            if stop_on_error:
                result.items.append(item)
                _write_summary(summary_path, result)
                raise
        except Exception as exc:  # noqa: BLE001
            item = BatchItemResult(
                source=label,
                status="error",
                error=f"Unexpected failure: {exc}",
            )
            logger.exception("Batch item crashed: %s", label)
            if stop_on_error:
                result.items.append(item)
                _write_summary(summary_path, result)
                raise PipelineError(f"Batch stopped: {exc}") from exc
        result.items.append(item)
        _write_summary(summary_path, result)

    return result


def _write_summary(path: Path, result: BatchResult) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(result.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
