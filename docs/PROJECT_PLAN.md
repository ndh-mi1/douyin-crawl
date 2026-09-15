# PROJECT PLAN

Roadmap for the Vietnamese video translation and dubbing pipeline.

**Rule:** Do not mark a phase completed unless the work exists in the repo and has been verified (tests and/or manual check recorded in `PROGRESS.md`).

## Product priorities

1. **Output quality (“xịn”)** over offline purity.
2. **Free** backends only for the default path (no paid API keys).
3. **Network OK** when free and it improves MT/TTS quality.
4. **Douyin ingestion is mandatory** (modular Source); local file input remains supported.
5. No Docker/DB for MVP; no credential harvesting; no commercial CAPTCHA SaaS.

## MVP definition

```text
local video
  → Chinese ASR (faster-whisper)
  → Chinese → Vietnamese translation (MyMemory default; Argos offline fallback)
  → Vietnamese TTS (edge-tts NamMinhNeural default)
  → Vietnamese subtitles
  → final MP4 (FFmpeg; optional Demucs keep-music dub)
```

Local file input is mandatory and must work without any URL downloader.

---

## Phase 0 — Project setup and security baseline

**Goal:** Persistent agent/docs context, security posture documented, repo inspectable.

**Deliverables:**
- `AGENTS.md`, `docs/*`, `.cursor/rules/*`
- Threat model and subprocess/dependency rules in `SECURITY.md`
- Clear inventory of what already exists vs planned

**Status:** COMPLETE (2026-08-25) — `AGENTS.md`, `docs/*` (incl. `REFERENCE_AUDIT.md`, `SECURITY.md`), `.cursor/rules/*`. Application pipeline still incomplete; see `PROGRESS.md`.

---

## Phase 1 — Local video input

**Goal:** Accept and validate local video files independently of any downloader.

**Requirements:**
- Supported: `.mp4`, `.mov`, `.mkv`, `.webm`
- Validate existence, extension, readability
- Detect FFmpeg availability with clear errors
- `VideoSource` abstraction; `LocalFileSource` first
- Typed errors (`VideoInputError`, `FFmpegError`, …)

**Status:** COMPLETE (2026-08-25) — validation + CLI + tests re-verified (`tests/test_input.py` 12 passed; FFmpeg on PATH).

---

## Phase 2 — FFmpeg audio extraction

**Goal:** `extract_audio(video_path, output_path)` → mono PCM WAV, 16 kHz.

**Requirements:**
- `subprocess` with argument list (`shell=False`)
- Fail clearly on non-zero FFmpeg exit
- Create output dirs; do not silently overwrite unrelated files
- Log command safely

**Status:** COMPLETE (2026-08-25) — `core/audio.py` + `tests/test_audio.py` (incl. real FFmpeg integration). CLI step `[2/6]`.

## Phase 3 — Local Whisper transcription

**Goal:** Chinese speech → timed segments via faster-whisper.

**Status:** COMPLETE (2026-08-25) — `core/transcriber.py` + mocked tests. CLI step `[3/6]`. Requires `pip install faster-whisper` for real runs (unit tests mock the model).

---

## Phase 4 — Chinese → Vietnamese translation

**Goal:** Translate **segment-by-segment** (never one giant string). Local backend preferred (e.g. Argos).

**Status:** COMPLETE (2026-08-25) — `core/translator.py` + mocked tests. CLI step `[4/6]`. Requires `pip install argostranslate` and offline zh→vi (or zh→en + en→vi) packages; never falls back to online APIs.

---

## Phase 5 — Vietnamese subtitle generation

**Status:** COMPLETE (2026-08-25) — `core/subtitle.py` + tests. CLI step `[5/6]` writes ASS + SRT under `temp/`.

---

## Phase 6 — Vietnamese TTS

**Status:** COMPLETE (2026-08-26) — `core/tts.py`. Default **edge-tts** `vi-VN-NamMinhNeural` (free, network). Offline: Piper / eSpeak / System.Speech / pyttsx3. Natural-pace timeline (mild `atempo` ≤ 1.2). CLI: `--dub`.

**Constraints:** Default TTS uses free Microsoft Edge neural (network). Offline backends available via `TTS_BACKEND`. Cloud paid APIs still not required.

---

## Phase 7 — Audio mixing / dubbing

**Status:** COMPLETE (2026-08-26) — Default `--dub` **keeps music** via Demucs (`core/separator.py`) then mixes TTS (`MUSIC_BED_VOLUME`). Flags: `--replace-audio`, `--duck-original`. `core/mixer.py` + renderer mux.

---

## Phase 8 — Final video rendering

**Status:** COMPLETE (2026-08-26) — `core/renderer.py` burns ASS to H.264 MP4; stream-copies audio by default; optional dub track / duck-mix. CLI → `output/{stem}_vi.mp4`.

---

## Phase 9 — CLI

**Status:** COMPLETE (2026-08-26) — `app.py` uses `run_pipeline`; `--help` examples; `--output` / `--job-id` / `--verbose` / `--version` / `--dub`.

---

## Phase 10 — Local web UI

**Status:** COMPLETE (2026-08-26) — `webui.py` FastAPI + single HTML page on `127.0.0.1:8765`; upload, model/device, optional dub, poll `status.json`, download output.

---

## Phase 11 — Optional URL input / download source

**Goal:** Optional `VideoSource` for direct HTTP(S) media URLs (helper).

**Status:** COMPLETE (2026-08-27) — `DirectUrlSource` + `resolve_to_local_video()`. Generic direct media only. **Douyin watch/channel URLs are handled by Phase 13 (Douyin Source), not by refusing them forever.**

---

## Phase 12 — Batch processing

**Goal:** Process multiple local files with isolated job dirs and simple status JSON (no DB).

**Status:** COMPLETE (2026-08-27) — `core/batch.py` + CLI `--batch` / `--batch-dir`.

---

## Phase 13 — Douyin Source (mandatory)

**Goal:** Given a Douyin account/channel/video URL, discover and acquire videos into local files, then feed the existing pipeline.

**Flow:**

```text
Douyin Source → Channel/Account discovery → Video discovery
  → Video metadata → Media acquisition → Validation → Pipeline
```

**Constraints:** Modular strategies; pipeline stays strategy-agnostic; document ToS/rate-limit risks; fail clearly on platform blocks. Do not mark this phase `BLOCKED` only because implementation is incomplete.

**Status:** COMPLETE (2026-08-27) — `core/douyin_source/` + yt-dlp strategy; CLI/UI wired. Live Douyin e2e verified with cookies file (see `PROGRESS.md`).

---

## Phase 14 — UI polish + output quality (“xịn”)

**Goal:** Optimize local Web UI (aesthetics + UX) and pipeline output quality (subs, MT, TTS, mix) without paid APIs.

**Plan:** `docs/PHASE14_PLAN.md` (workstreams A–G, sub-phases 14.1–14.4, acceptance criteria).

**Status:** COMPLETE (2026-08-27) — see `PROGRESS.md` Phase 14 entries. Manual listen-check optional.

---

## Phase 15 — Channel feed & quality tuning

**Goal:** Quét kênh tự động hàng ngày (3-4 video), UI quản lý thẻ kênh, duck mix, dải mờ che sub gốc.
**Status:** COMPLETE (2026-08-30).

---

## Phase 16 — Browser listing & Whisper hallucination filters

**Goal:** Dùng Playwright Chromium đọc JSON danh sách video Douyin của trang cá nhân; lọc ảo giác Whisper khi video không lời.
**Status:** COMPLETE (2026-08-30).

---

## Phase 17 — Hybrid Architecture: Web MVP & Windows App + PayOS

**Goal:** Thương mại hóa công cụ dưới mô hình Hybrid:
1. **Đường Web:** Máy chủ xử lý, hàng đợi 1 worker, <180s, dải che kéo thả 0-1, 1 clip miễn phí, TTL 24h xóa file, disclaimer bắt buộc.
2. **Đường Windows App:** Khách chạy local, không chờ hàng đợi, khách tự điền Gemini key / Douyin cookie, output lưu tại máy khách.
3. **Thanh toán chung:** PayOS gói 50k (20 clip) & 100k (50 clip), webhook có chữ ký HMAC-SHA256, trừ credit idempotent theo `job_id`.
4. **Cascade polish:** Gemini 3.6 Flash → Flash-Lite → Groq/OpenRouter :free → MT.

**Status:** COMPLETE (2026-09-05) — Xem chi tiết `docs/PROGRESS.md`.

---

## Phase 18 — Pure Next.js Frontend, Luminous Glow System & App Hardening

**Goal:** Tối ưu hóa UI/UX và bảo mật sản phẩm:
1. **100% Next.js:** Xóa hoàn toàn file HTML cũ `webui_static/index.html`. Backend chỉ phục vụ các trang tĩnh export từ Next.js.
2. **Luminous Glow System:** Hiệu ứng phát quang Electric Lime, nút tối sang trọng, thẻ có spotlight xuyên tâm, ambient background auras.
3. **Bảo mật Windows App:** Biên dịch `.py` sang bytecode `.pyc`, loại bỏ công cụ dev `scripts/` khỏi zip phát hành.
4. **Logo nhận diện mới:** Thiết kế monogram "DT" chuẩn Industrial Editorial.

**Status:** COMPLETE (2026-09-05).

---

## Phase 18.5 — Hoàn Thiện Tool Dịch Lẻ (Golden Baseline) & Đóng Gói Windows App

**Goal:** Chuẩn hóa toàn bộ pipeline Dịch Lẻ làm tiêu chuẩn vàng bất biến cho toàn hệ thống:
1. **Phụ đề căn chính giữa thanh mờ:** Tự động tính toán `MarginV` theo `cover_top`..`cover_bottom` để sub Việt luôn nằm chính giữa dải mờ che sub Trung.
2. **Loại bỏ Review Gate:** Xóa bỏ `pause_for_review`, pipeline chạy mượt 100% không bị treo ở `waiting_review`.
3. **Tắt cào ngầm:** Tắt `FEED_SCHEDULER_ENABLED = False`, không auto cào khi mở app.
4. **Gắn Video Mẫu lên Landing Page:** Khung player 9:16 smartphone trực tiếp tại `/` kèm thông số kỹ thuật (Ducking 22%, NamMinh +0%, Capsule badge).
5. **Đóng gói Windows App:** `Douyin-Vi-App-Windows.zip` kèm FFmpeg và auto-install requirements.
6. **Token Economics:** Phân tích chi phí BYOK Gemini (~5,3 đ/clip) và cơ chế tự động Fallback sang Cascade MT nếu hết token/hạn mức.

**Status:** COMPLETE (2026-09-12) — 314/314 tests PASSED.

---

## Phase 18.6 (KẾ HOẠCH PHIÊN TỚI) — Nâng Cấp & Đồng Bộ Tab "Quản Lý Kênh" (`/kenh`)

**Goal:** Kế thừa toàn bộ chuẩn mực của Tool Dịch Lẻ sang giao diện Quản lý đa kênh:
1. **Đồng bộ Pipeline:** Áp dụng cùng thuật toán che sub kéo thả, phụ đề tự căn giữa dải mờ, giọng đọc NamMinh + Ducking 22%, preset ASS, và capsule branding badge cho từng kênh.
2. **Quản lý đa kênh (tối đa 5 kênh):** Cấu hình độc lập (Avatar kênh, Tên hiển thị, Số clip/ngày, Con trỏ thời gian riêng, Cách ly lỗi).
3. **Playwright Creator Ingest:** Cào danh sách video creator Douyin trực tiếp qua JSON trang người dùng, cơ chế mở popup giải Captcha khi cần.
4. **Hàng đợi & Thư viện kênh:** Hiển thị danh sách video theo dõi, trạng thái xử lý từng video, nút tải trực tiếp MP4 và Reels băm (3–90s).

---

## Phase 18.7 (KẾ HOẠCH PHIÊN TỚI) — Tinh Chỉnh Tiểu Tiết Web, Nhận Diện Thương Hiệu & Sửa Lỗi Đường Dẫn

**Goal:** Hoàn thiện trải nghiệm người dùng tổng thể trước khi ra mắt công chúng:
1. **Đồng nhất tên công cụ / Thương hiệu:** Rà soát và đồng bộ toàn bộ Logo, Header, Navbar, Tab title, Metadata.
2. **Cắt tỉa văn bản:** Xóa bỏ các placeholder kỹ thuật thừa, từ ngữ rườm rà trên Landing Page, Modal Auth, Workspace.
3. **Rà soát & Sửa lỗi Router:** Kiểm tra toàn diện các liên kết, đảm bảo không có link 404 (`/terms`, `/privacy`, `/refund`, `/kenh`, `/dich-le`), tối ưu hóa tốc độ chuyển trang.

---

## Phase 19 — Hoàn Thiện, Bảo Mật, Cloud Deployment (Vercel + Render + PayOS) & Đóng Gói Thương Mại Hóa

**Goal:** Chuẩn bị toàn diện 5 ưu tiên tối thượng đưa sản phẩm **douyintrans 2.0** ra thị trường thương mại:
1. **[ƯU TIÊN 1] Khóa Chặt Tool Core Dịch Lẻ (Golden Baseline):** Đồng bộ `gemini_model` xuyên suốt UI -> Backend -> Pipeline, chuẩn hóa che sub mờ tự động căn giữa chữ, ducking 22%, capsule badge, hardware-accelerated MP4, và 134+ tests passed.
2. **[ƯU TIÊN 2] Rà Soát Bảo Mật Toàn Diện (Security & Git Hygiene):** Chặn triệt để `bin/` (FFmpeg 444MB), `*.zip`, `node_modules/`, `temp/**`, bảo vệ 100% secrets và API keys.
3. **[ƯU TIÊN 3] Đóng Gói & Triển Khai Cloud:** Vercel (Next.js Static/Edge) + Render (FastAPI Docker Container kèm FFmpeg) + Supabase Database Persistence (chống mất credit khi restart) + Webhook PayOS VietQR tự động. Định vị Web làm showroom phễu dùng thử để bán bản Desktop.
4. **[ƯU TIÊN 4] Đóng Gói Windows App Lần Cuối — Bảo Vệ Mã Nguồn (.pyc) & Onboarding Kit:** Biên dịch 100% sang bytecode `.pyc` (xóa sạch file `.py` mã nguồn gốc), tích hợp `bin/ffmpeg.exe`, đính kèm tài liệu người dùng `HUONG-DAN-SU-DUNG.txt` trong bản zip.
5. **[ƯU TIÊN 5] Tinh Chỉnh UI/UX, Bảng Giá, Sales Kit & Nghiệm Thu:** Bảng giá minh bạch (0đ / 50k / 100k), kịch bản bán hàng & split-screen video Before/After, test tay toàn diện sẵn sàng thương mại hóa.

**Status:** IN PROGRESS (Đang triển khai theo 5 ưu tiên tối thượng).

---

## Explicit non-goals (MVP)

- Docker, Redis, Celery, database
- Paid cloud APIs as required path for MT/TTS
- Replacing Douyin Source with manual-upload-only as the product
- Over-engineered distributed architecture

