# AGENTS.md — Project entry point for Cursor agents

## PROJECT NAME

**douyintrans** (Nền tảng dịch thuật & lồng tiếng video Douyin sang tiếng Việt chuẩn xịn)

## PROJECT PURPOSE

Build a **Windows App** (primary runtime) that ingests Douyin and produces high-quality Vietnamese-subtitled/dubbed MP4, plus a **Web showroom** (landing, PayOS top-up, App download). Cloud does **not** run the heavy pipeline.

MVP path (on customer PC):

```text
Douyin Source → local video
  → Chinese ASR → Vietnamese translation → Vietnamese TTS → Vietnamese subtitles → final MP4
```

Billing: **1 credit = 1 minute** of source video (ceil, min 1); new accounts get **10 free minutes**.

### Product priorities (source of truth)

1. **Output must be “xịn”** — natural VI speech, accurate subs, keep BGM when dubbing.
2. **Free only** — no paid API keys as the normal path (MT/TTS).
3. **Offline not required** — free network backends (Edge TTS NamMinh, MyMemory, …) are default when better.
4. **Douyin ingestion is mandatory** — do not downgrade to manual-upload-only; do not mark it `BLOCKED` only because it is hard.
5. Still: no Docker/DB; no credential harvesting; no commercial CAPTCHA-solving SaaS.

Primary stack (current defaults): Python 3.11+, FFmpeg, faster-whisper, **auto MT** (Google→MyMemory), **edge-tts** `vi-VN-NamMinhNeural`, **dub-over-original mix** (`duck`), modular pipeline. Web UI pauses for **translation review** before TTS/render.

Demucs keep-music is **opt-in only** (user decision 2026-08-28): its bed sounded buzzy and it cost ~20 min per 7-min clip.

## CURRENT STATUS

| Item | Reality |
|------|---------|
| Phase | **18.7** (Chuẩn hóa thương hiệu douyintrans, Thiết kế Logo mới, Tách 3 phân hệ độc lập /dich-le, /kenh, /kho-video, Đóng gói Windows App) |
| Brand | **douyintrans**: Đồng bộ toàn bộ Navbar, Footer, Meta title, Landing page, Điều khoản, Bảo mật, Hoàn tiền và Windows App |
| Working e2e | **#/dich-le** (Golden Baseline: Douyin URL → Whisper → Gemini Polish → Edge TTS NamMinh → Ducking 22% → Sub căn giữa thanh mờ → Capsule Badge → MP4); **#/kenh** (Brand Profile Manager); **#/kho-video** (Video Library & Reels Gallery) |
| Web UI | **100% Next.js App Router** — Landing `/` (Live Demo video 9:16 + Tech Specs + PayOS Pricing); `/dich-le` = Workspace dịch lẻ; `/kenh` = Quản lý thẻ kênh; `/kho-video` = Kho video thành phẩm; `/terms`, `/privacy`, `/refund` |
| Pipeline Core | **Dịch Lẻ là Golden Baseline bất biến**: Toàn bộ luồng xử lý video (che sub kéo thả, sub tự động căn giữa thanh mờ, capsule badge, ducking 22%) đã được kiểm chứng chuẩn chỉ; mọi tính năng mở rộng (kênh, batch, scheduler) kế thừa trực tiếp từ đây |
| Packaging | **Portable Windows App**: `dist/douyintrans-App-Windows.zip` (~205.8 MB) kèm `bin/ffmpeg.exe`, `.pyc` bảo mật, và `Chay-App.bat` tự động kiểm tra/cài đặt `requirements.txt` khi thiếu |
| Runtime | **App-only pipeline** (2026-09-26): Web = showroom + nạp phút + tải App; cloud `WEB_PIPELINE_ENABLED=0`. Billing **1 credit = 1 phút** (free 10; gói 30/70/160) |
| Startup Clean | **Tắt auto-cào khi mở app**: `FEED_SCHEDULER_ENABLED = False`, xóa bỏ `_feed_scheduler_startup` khỏi FastAPI, giải phóng 100% tài nguyên máy |
| Review Gate | **Xóa bỏ hoàn toàn `pause_for_review`**: Pipeline chạy 1 mạch 100% tới `done`, không bị dừng ở trạng thái `waiting_review` |
| Subtitles | **Căn giữa thanh mờ**: Tự động tính toán tọa độ `MarginV` theo `cover_top` và `cover_bottom` để phụ đề tiếng Việt luôn nằm chính giữa dải mờ che sub Trung |
| Gemini BYOK | Khách tự nạp key cá nhân: chi phí siêu rẻ ~**5,3 VNĐ/clip** (hoặc 0đ với Free tier 1.500 req/ngày). Nếu hết token/tiền, **tự động fallback sang Cascade MT**, video vẫn hoàn thành bình thường |
| PyAV | Ghim `av<18`: Smart App Control chặn DLL bản 18.x làm faster-whisper không import được |
| Watermark | Capsule Badge phong cách viên thuốc ở mép trên: `[ (Avatar tròn) @handle ]` tạo bằng Pillow, không che sub |
| Quality defaults | Preset Xịn mặc định; 9:16 ASS; MT context; **dub-over (`duck`) mặc định**, bed 0.22 / dub 1.12; Edge NamMinh `+0%`; Gemini nhận ngân sách ký tự theo thời lượng cue |
| Tốc độ | Edge TTS 4 luồng (`TTS_EDGE_CONCURRENCY`), render `h264_qsv` chọn bằng thăm dò thật (`core/encoder_probe.py`), feed 2 clip cùng lúc (`FEED_CONCURRENCY`). Clip 71 s: 439 s → 309 s |
| ASR device | CPU. CUDA gated behind a real decode probe (`core/cuda_probe.py`); this machine lacks `cublas64_12.dll` |
| Channel listing | **Playwright Chromium** đọc JSON của chính trang kênh. Profile bền `temp/douyin_browser`; captcha → mở cửa sổ cho người dùng tự xác minh |
| Reels prep | Sau render có khâu `publish`: **ảnh bìa** (`core/thumbnail.py`, Pillow) + **băm đoạn 3–90 s 9:16** (`core/splitter.py`). Clip dưới 90s và đúng 9:16 giữ nguyên |
| Not implemented | Auto Facebook upload; paid cloud rendering workers (hiện tại ưu tiên Desktop App) |
| Docs truth | `docs/` + `.cursor/rules/`. |

Do **not** invent completed features. Do **not** mark phases done without verification.

## WHERE TO READ FIRST

1. `AGENTS.md` (this file)
2. `docs/PROJECT_PLAN.md`
3. `docs/PROGRESS.md`
4. `docs/ARCHITECTURE.md`
5. `docs/DECISIONS.md`
6. `docs/TODO.md`
7. `docs/SECURITY.md`
8. Relevant `.cursor/rules/*.mdc`
9. `docs/REFERENCE_AUDIT.md` before using any external/reference repo ideas

Then inspect existing code under `app.py`, `config.py`, `core/`, `tests/` before editing.

### Reference repo (`Caoboi1/douyin-vi-pipeline`)

- **Static study only** — do not clone, install, or run it.
- Only learn from files marked **SAFE TO STUDY** in `docs/REFERENCE_AUDIT.md`.
- Reimplement independently; never paste whole files from that repo.

## PERMANENT BEHAVIOR RULES

- Inspect before editing; preserve useful existing code; do not delete unrelated files.
- Plan before large changes; prefer the smallest safe change.
- Test after change; never pretend tests passed if they were not run.
- After meaningful work: update `docs/PROGRESS.md` and `docs/TODO.md`.
- On architecture changes: update `docs/ARCHITECTURE.md` and `docs/DECISIONS.md`.
- On security / network-policy changes: update `docs/SECURITY.md`.
- Never invent completed work or fake success messages.
- Never blindly copy external repositories; implement independently unless a dependency is explicitly reviewed and adopted.
- Optimize for **free + high output quality**; offline backends are fallbacks, not the goal.
- **Douyin ingestion is mandatory** — implement behind modular strategies; do not replace with manual upload.
- Do not harvest credentials; no commercial CAPTCHA-solving SaaS; keep secrets in env vars only when needed.
- Do not run as Administrator by default.
- Do not mark Douyin Source `BLOCKED` solely because scraping is difficult or incomplete.

## QUICK MAP

| Path | Role |
|------|------|
| `app.py` | CLI entry |
| `webui.py` | Local FastAPI UI (127.0.0.1) |
| `frontend/` | Next.js UI (App router, static export to `frontend/out`) |
| `scripts/launch_webui.ps1` | Desktop launcher |
| `assets/app.ico` | App icon |
| `config.py` | Env-overridable settings |
| `core/` | Pipeline modules |
| `tests/` | Unit tests |
| `input/` `output/` `temp/` `logs/` `models/` | Working dirs |
| `docs/` | Persistent project memory |
| `.cursor/rules/` | Always-on agent constraints |
