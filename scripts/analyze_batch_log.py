"""Explain where wall-clock time went in a channel-batch log.

The pipeline logs one ``Job <id> stage=<name> progress=<n>`` line per stage, so
the real duration of a stage is the difference between two of those stamps. Any
long silence between two consecutive log lines is time the batch spent waiting
on something it never reported, which is exactly what this script surfaces.

    python scripts/analyze_batch_log.py logs/batch_ktnl4.log
    python scripts/analyze_batch_log.py <terminal file> --gap 60
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

LINE_RE = re.compile(r"^(?P<h>\d{2}):(?P<m>\d{2}):(?P<s>\d{2})\s+(?P<rest>.*)$")
STAGE_RE = re.compile(r"Job (?P<job>\S+) stage=(?P<stage>\S+)")
JOB_ID_RE = re.compile(r"\b(?P<job>\d{8}_\d{6}_dy_\d+)\b")

# The batch log is written by the pipeline, so stage order is fixed. Keeping an
# explicit order makes the summary table readable instead of dict-ordered.
STAGE_ORDER = [
    "acquire",
    "audio",
    "transcribe",
    "translate",
    "gemini",
    "tts",
    "subtitle",
    "render",
]


@dataclass(frozen=True)
class Event:
    """One log line with its wall-clock offset in seconds from the first line."""

    offset: float
    clock: str
    text: str


@dataclass
class Gap:
    seconds: float
    before: Event
    after: Event
    job: str = ""
    stage: str = ""


@dataclass
class Job:
    job_id: str
    start: float
    end: float = 0.0
    stages: dict[str, float] = field(default_factory=dict)

    @property
    def total(self) -> float:
        return max(0.0, self.end - self.start)


def read_events(path: Path) -> list[Event]:
    """
    Parse timestamped lines, unwrapping PowerShell's hard-wrapped output.

    The log is Vietnamese text captured through ``Tee-Object``, so it can hold
    replacement characters and lines broken mid-path. Untimestamped lines are
    continuations of the previous entry and carry no time information.
    """
    raw = path.read_text(encoding="utf-8", errors="replace").splitlines()
    events: list[Event] = []
    day_offset = 0.0
    previous = -1.0

    for line in raw:
        stripped = line.strip()
        # PowerShell prefixes the first line of a native command's output.
        if stripped.startswith("python :"):
            stripped = stripped[len("python :") :].strip()
        match = LINE_RE.match(stripped)
        if not match:
            continue
        seconds = (
            int(match.group("h")) * 3600
            + int(match.group("m")) * 60
            + int(match.group("s"))
        )
        if previous >= 0 and seconds + day_offset < previous - 3600:
            day_offset += 86400.0
        absolute = seconds + day_offset
        previous = absolute
        events.append(
            Event(
                offset=absolute,
                clock=f"{match.group('h')}:{match.group('m')}:{match.group('s')}",
                text=match.group("rest").strip(),
            )
        )

    if not events:
        return []
    base = events[0].offset
    return [Event(e.offset - base, e.clock, e.text) for e in events]


def _stage_marks(events: list[Event]) -> list[tuple[float, str, str]]:
    marks: list[tuple[float, str, str]] = []
    for event in events:
        found = STAGE_RE.search(event.text)
        if found:
            marks.append((event.offset, found.group("job"), found.group("stage")))
    return marks


def build_jobs(events: list[Event]) -> list[Job]:
    """
    Split the run into jobs and measure each stage from stamp to stamp.

    A stage lasts until the next stage stamp of the same job. The final stage
    (render) lasts until the job's last log line, and everything before the
    first stamp is the acquisition step, where the video is downloaded.
    """
    marks = _stage_marks(events)
    if not marks:
        return []

    last_offset: dict[str, float] = {}
    for event in events:
        found = JOB_ID_RE.search(event.text)
        if found:
            last_offset[found.group("job")] = event.offset

    order: list[str] = []
    for _, job_id, _ in marks:
        if job_id not in order:
            order.append(job_id)

    jobs: list[Job] = []
    for index, job_id in enumerate(order):
        own = [(offset, stage) for offset, jid, stage in marks if jid == job_id]
        first_stamp = own[0][0]
        # Acquisition starts when the previous job stopped logging, or at the
        # very beginning of the run for the first job.
        acquire_start = jobs[index - 1].end if index else 0.0
        job = Job(job_id=job_id, start=acquire_start)
        job.end = max(last_offset.get(job_id, first_stamp), own[-1][0])

        job.stages["acquire"] = max(0.0, first_stamp - acquire_start)
        for position, (offset, stage) in enumerate(own):
            following = own[position + 1][0] if position + 1 < len(own) else job.end
            job.stages[stage] = job.stages.get(stage, 0.0) + max(0.0, following - offset)
        jobs.append(job)
    return jobs


def find_gaps(events: list[Event], threshold: float) -> list[Gap]:
    """Silences longer than ``threshold`` seconds, with their neighbours."""
    marks = _stage_marks(events)
    gaps: list[Gap] = []
    for previous, current in zip(events, events[1:], strict=False):
        delta = current.offset - previous.offset
        if delta < threshold:
            continue
        job = stage = ""
        for offset, jid, stg in marks:
            if offset <= previous.offset:
                job, stage = jid, stg
            else:
                break
        gaps.append(Gap(seconds=delta, before=previous, after=current, job=job, stage=stage))
    return gaps


def _short(text: str, width: int = 96) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= width else flat[: width - 1] + "…"


def _mmss(seconds: float) -> str:
    return f"{int(seconds) // 60:d}m{int(seconds) % 60:02d}s"


def report(path: Path, threshold: float, stall: float = 600.0) -> int:
    events = read_events(path)
    if not events:
        print(f"Không đọc được dòng log có dấu thời gian nào trong {path}")
        return 1

    jobs = build_jobs(events)
    gaps = find_gaps(events, threshold)
    span = events[-1].offset

    print(f"File: {path}")
    print(
        f"Khoảng thời gian trong log: {events[0].clock} → {events[-1].clock} "
        f"= {span / 60:.1f} phút ({len(events)} dòng có dấu thời gian)"
    )

    stage_names = [s for s in STAGE_ORDER if any(s in j.stages for j in jobs)]
    extra = sorted({s for j in jobs for s in j.stages} - set(stage_names))
    stage_names += extra

    print("\n== Thời gian từng giai đoạn của từng job (giây) ==")
    header = f"{'job':<36}" + "".join(f"{s:>11}" for s in stage_names) + f"{'tổng':>11}"
    print(header)
    print("-" * len(header))
    totals = dict.fromkeys(stage_names, 0.0)
    for job in jobs:
        row = f"{job.job_id:<36}"
        for stage in stage_names:
            value = job.stages.get(stage, 0.0)
            totals[stage] += value
            row += f"{value:>11.0f}"
        row += f"{job.total:>11.0f}"
        print(row)
    print("-" * len(header))
    grand = sum(j.total for j in jobs)
    print(
        f"{'TỔNG':<36}"
        + "".join(f"{totals[s]:>11.0f}" for s in stage_names)
        + f"{grand:>11.0f}"
    )

    print("\n== Tỉ lệ theo giai đoạn cho cả lô ==")
    for stage, value in sorted(totals.items(), key=lambda kv: kv[1], reverse=True):
        share = 100.0 * value / grand if grand else 0.0
        print(f"  {stage:<12} {value:>8.0f}s  ({_mmss(value):>9})  {share:5.1f}%")

    print(f"\n== Khoảng trống trên {threshold:.0f} giây (thời gian không báo cáo) ==")
    if not gaps:
        print("  Không có khoảng trống nào.")
    for gap in gaps:
        where = f"{gap.job} / stage={gap.stage}" if gap.job else "(ngoài job)"
        print(
            f"\n  {gap.before.clock} → {gap.after.clock}  "
            f"= {gap.seconds:.0f}s ({_mmss(gap.seconds)})  [{where}]"
        )
        print(f"    trước: {_short(gap.before.text)}")
        print(f"    sau  : {_short(gap.after.text)}")

    quiet = sum(g.seconds for g in gaps)
    print(
        f"\nTổng thời gian nằm trong các khoảng trống > {threshold:.0f}s: "
        f"{quiet:.0f}s = {quiet / 60:.1f} phút "
        f"({100.0 * quiet / span if span else 0.0:.1f}% cả lô)"
    )

    # A quiet stretch of a minute or two is normal: Whisper decoding and the
    # FFmpeg render both work silently. A stretch of many minutes is not work,
    # it is the batch stuck waiting for something.
    stalls = [g for g in gaps if g.seconds >= stall]
    lost = sum(g.seconds for g in stalls)
    print(
        f"Trong đó {len(stalls)} khoảng trống ≥ {stall:.0f}s là bất thường "
        f"(không phải công việc thầm lặng): {lost:.0f}s = {lost / 60:.1f} phút "
        f"({100.0 * lost / span if span else 0.0:.1f}% cả lô)"
    )
    for gap in stalls:
        print(
            f"    {gap.before.clock} → {gap.after.clock}  {gap.seconds / 60:.1f} phút  "
            f"stage={gap.stage or '?'}"
        )
    active = span - lost
    print(
        f"Thời gian lô thực sự làm việc (đã trừ các khoảng bất thường): "
        f"{active:.0f}s = {active / 60:.1f} phút"
        + (f", trung bình {active / len(jobs) / 60:.1f} phút mỗi clip" if jobs else "")
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, help="Batch log or terminal capture file")
    parser.add_argument(
        "--gap",
        type=float,
        default=60.0,
        help="Ngưỡng khoảng trống tính bằng giây (mặc định 60)",
    )
    parser.add_argument(
        "--stall",
        type=float,
        default=600.0,
        help="Từ bao nhiêu giây thì coi khoảng trống là bất thường (mặc định 600)",
    )
    args = parser.parse_args(argv)
    if not args.log.is_file():
        print(f"Không thấy file: {args.log}")
        return 2
    return report(args.log, args.gap, args.stall)


if __name__ == "__main__":
    raise SystemExit(main())
