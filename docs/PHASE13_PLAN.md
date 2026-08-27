# PHASE 13 PLAN — Douyin Source (mandatory)

Canonical copy for agents. Executable plan file also under `.cursor/plans/douyin_source_phase_13_*.plan.md`.

## Requirement

Douyin ingestion is **mandatory**. Do not replace with manual-upload-only. Do not mark `BLOCKED` only because implementation is hard.

## Flow

```text
Douyin URL (video | account)
  → resolve → discover (limit default 4) → metadata
  → media acquire (YtDlpStrategy) → validate → run_pipeline
  → Web UI results → user posts to Facebook manually
```

## Module

`core/douyin_source/`: `resolver`, `discovery`, `metadata`, `acquisition` + `strategies/ytdlp.py`, `service`, `state`.

Pipeline never imports yt-dlp directly.

## Steps

13.0 skeleton → 13.1 resolver → 13.2 yt-dlp → 13.3 service/state → 13.4 CLI/dispatcher → 13.5 UI ingest API → 13.6 docs → 13.7 UI library (drop/receive).

## Out of scope

Auto Facebook upload; TikTok/YouTube as primary source; clone reference repo; Docker/DB.
