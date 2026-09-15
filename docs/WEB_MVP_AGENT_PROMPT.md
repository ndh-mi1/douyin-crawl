# Prompt bàn giao — Hybrid Web + App (douyin-crawl)

Copy toàn bộ từ «Vai trò» đến hết sang **Agent mode** mới.

---

## Vai trò

Bạn implement trong repo `D:\project\douyin` (Windows, Python, FastAPI `webui.py`, pipeline `core/`).  
Đọc `AGENTS.md`, `docs/`, `.cursor/rules/`, và plan Cursor **Web MVP + App hybrid** (`dfy_cho_thuê_tool_31ccabcb.plan.md`).

Trả lời user **tiếng Việt**. Commit chỉ khi được yêu cầu.

## Sản phẩm (hybrid — đã chốt)

Hai đường, cùng tài khoản / PayOS credit:

### A) Web — chạy trên máy chủ của chủ tool (máy user vận hành hoặc VPS sau)

- Khách mở web → **hàng đợi** (concurrency **1**, dự ít khách).
- 1 link video Douyin **hoặc** upload; chỉ **&lt; 180 giây**.
- Che sub: kéo 2 thanh trên preview → `cover_top` / `cover_bottom` (0–1).
- Giọng Edge TTS; `@handle` + logo optional.
- Polish: **Gemini của chủ tool** → Flash-Lite → Groq/OpenRouter `:free` → MT.
- Free **1 clip** / account; sau đó trừ **credit**.
- File tải **24h** sau khi done rồi xóa trên server.
- Disclaimer bắt buộc (khách chịu trách nhiệm nội dung).

### B) App Windows — chạy trên máy khách (không chờ hàng đợi Web)

- Đóng gói tool hiện có (launcher / webui local / installer đơn giản).
- Pipeline **local** trên máy khách → **không** xếp hàng chung với Web.
- Khách tự điền **GEMINI_API_KEY** và cookies Douyin **trên máy họ** (không gửi key về server).
- Trước/sau job: **check license + trừ credit** qua API account (PayOS đã mua).
- Cùng rule **&lt; 3 phút**, ideally tái sử dụng UI che sub / brand.
- Output lưu máy khách.

Khách được chọn rõ trên landing: **Web (có thể chờ)** vs **Tải App (chạy máy tôi, không chờ hàng đợi)**.

## Bước 0 — BẮT BUỘC trước feature

Purge dữ liệu cá nhân:

- Xóa nội dung: `output/**`, `temp/jobs/**`, `temp/douyin/**` (giữ `temp/douyin_cookies.txt` trừ khi user bảo xóa), `temp/feed_config.json`, `temp/feed_state.json`, `input/**` thử, `delivery/**` nếu có.
- Giữ: code, tests, docs, `.venv`, `models/`, `temp/local_secrets.env`.
- **Không** in cookies / API keys ra chat.
- Ghi `docs/PROGRESS.md`.

## Thanh toán

- **PayOS** bán gói credit (50k→20 clip, 100k→50 clip; lẻ 3–5k nếu làm được không lỗ phí).
- Webhook cộng credit; verify chữ ký PayOS.
- Web trừ credit khi job thành công; App trừ qua API (idempotent theo job id).
- Secrets `PAYOS_*` trong env; cập nhật `docs/SECURITY.md` + `docs/DECISIONS.md`.

## Thứ tự implement đề xuất

1. Purge + cập nhật docs (PROJECT_PLAN, TODO, PROGRESS, playbook hybrid).  
2. Duration gate &lt;180s.  
3. Cover kéo thả (shared).  
4. Web queue (1 worker) + TTL 24h + free 1 + account stub.  
5. PayOS credit.  
6. Polish backup cascade (server keys).  
7. App: đóng gói Windows + settings key khách + API license/credit.  
8. (Thấp) DFY pack script — không chặn A/B.

## Tái sử dụng code

- `webui.py`, `webui_static/index.html`, `core/pipeline.py`, `core/renderer.py`, `core/tts.py`, `core/translator_gemini.py`, `core/douyin_source/`.
- Không Docker/Redis/Celery cho MVP ít khách.
- Không commercial CAPTCHA SaaS; Douyin cookies qua file/env local.

## Kiểm thử

- Web: clip &lt;3 phút OK; ≥3 phút reject; queue 1; free 1 hết thì chặn; PayOS sandbox cộng credit.
- App: chạy local không phụ thuộc queue Web; thiếu Gemini key khách → lỗi rõ; credit check fail → không chạy.
- Không fake test passed. Cập nhật PROGRESS/TODO.

## Không làm

- Sửa plan Cursor trừ khi user yêu cầu.
- Crawl cả kênh trên Web công khai; auto upload Facebook; bắt App upload video lên server bạn.
- Commit secrets; lộ cookies.

## Xong khi

- Purge xong; Web chờ hàng đợi hoạt động; App chạy máy khách không chờ queue; PayOS credit dùng được cả hai đường; docs phản ánh hybrid.

---

Hết prompt.
