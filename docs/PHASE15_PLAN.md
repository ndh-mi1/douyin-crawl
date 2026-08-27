# Phase 15 — Channel feed + Gemini polish + multi-page UI

**Goal:** One Douyin channel URL → daily auto-ingest 3–4 videos bottom-up → MT → Gemini polish → MP4 on web.

## Status: IN PROGRESS (2026-08-27)

## Delivered (MVP slice)

- `core/channel_feed.py` — catalog bottom-up, daily limit, sequential `run_pipeline`
- `core/translator_gemini.py` — `GEMINI_API_KEY`, polish after MT
- Web UI menu: **Kênh tự động** / **Dịch thủ công** / **Trang khác**
- APIs: `/api/feed`, `/api/feed/config`, `/api/feed/refresh-catalog`, `/api/feed/run`
- Scheduler thread on webui startup (`FEED_SCHEDULER_ENABLED`)

## Setup

```powershell
$env:GEMINI_API_KEY = "your-key"
# optional
$env:FEED_DAILY_LIMIT = "4"
python webui.py
```

Open `http://127.0.0.1:8765/#/pc-setup/daily` → paste channel URL → Lưu → Làm mới catalog → Chạy hôm nay. Xem output: tab **② Dịch & xem**.

## Next

- [ ] Per-page routes (`#/pages/…`) + shared layout component
- [ ] Feed progress UI while sequential pipeline runs (long Demucs)
- [ ] Windows Task Scheduler doc as alternative to in-process scheduler
- [ ] Gemini cost/rate-limit handling + retry
