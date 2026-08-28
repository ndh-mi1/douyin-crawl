# AGENTS.md — Project entry point for Cursor agents

## PROJECT NAME

**douyin** (Vietnamese video translation & dubbing)

## PROJECT PURPOSE

Build a Windows tool that **ingests Douyin** (channel/account/video URLs), then produces a **high-quality** Vietnamese-subtitled and dubbed MP4.

MVP path:

```text
Douyin Source → local video
  → Chinese ASR → Vietnamese translation → Vietnamese TTS → Vietnamese subtitles → final MP4
```

Local files and direct CDN URLs remain supported inputs; they do **not** replace Douyin ingestion.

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
| Phase | **0–15** (channel feed + Gemini polish in progress) |
| Working e2e | **#/kenh/<id>** chạy kênh + **#/dich-le** dịch link lẻ → MT → Gemini → MP4 |
| Web UI | **douyin-crawl** — landing `#/kenh` là menu thẻ kênh (+ Thêm kênh); `#/kenh/<id>` = tool riêng + hàng đợi + MP4 (nút Tải để đăng Reels); `#/dich-le` = link lẻ |
| Feed | **Đa kênh, tối đa 5** (`FEED_MAX_CHANNELS`), **mỗi kênh có cấu hình riêng** (tên, clip/ngày, âm thanh, preset, Gemini), con trỏ riêng, lỗi cô lập; API `/api/channels` |
| Quality defaults | Preset Xịn mặc định; 9:16 ASS; MT context; **dub-over (`duck`) mặc định**, bed 0.22 / dub 1.12; Edge NamMinh `+0%` (bỏ `-5%` vì dub tụt sau thoại gốc); Gemini nhận ngân sách ký tự theo thời lượng cue |
| ASR device | CPU. CUDA gated behind a real decode probe (`core/cuda_probe.py`); this machine lacks `cublas64_12.dll` |
| Known ops | Cookies: `temp/douyin_cookies.txt` (extension export); `/note/` URLs rejected; dedupe → tick Tải lại |
| Channel listing | **Playwright Chromium** đọc JSON của chính trang kênh (yt-dlp không còn extractor trang user; HTTP thuần bị captcha). Cài một lần: `python -m playwright install chromium`. Profile bền `temp/douyin_browser`; captcha → mở cửa sổ cho người dùng tự xác minh |
| Not implemented | Auto Facebook upload; paid APIs |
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
| `webui_static/index.html` | UI markup/CSS/JS |
| `scripts/launch_webui.ps1` | Desktop launcher |
| `assets/app.ico` | App icon |
| `config.py` | Env-overridable settings |
| `core/` | Pipeline modules |
| `tests/` | Unit tests |
| `input/` `output/` `temp/` `logs/` `models/` | Working dirs |
| `docs/` | Persistent project memory |
| `.cursor/rules/` | Always-on agent constraints |
