# Prompt bàn giao — Web showroom + App-only + credit phút

Copy toàn bộ từ «Vai trò» đến hết sang **Agent mode** mới khi cần tiếp tục.

---

## Vai trò

Bạn implement trong repo `D:\project\douyin` (Windows, Python, FastAPI `webui.py`, pipeline `core/`).  
Đọc `AGENTS.md`, `docs/`, `.cursor/rules/`.

Trả lời user **tiếng Việt**. Commit chỉ khi được yêu cầu.

## Sản phẩm (đã chốt 2026-09-26)

### Web (Vercel + Render API nhẹ)

- Landing giới thiệu, FAQ, bảng giá, đăng nhập / đăng ký, nạp PayOS.
- CTA chính: **Tải Windows App**.
- **Không** chạy pipeline dịch video trên cloud (`WEB_PIPELINE_ENABLED=0`).
- Giữ: `/api/account/*`, PayOS, `/api/app/check-license`, `/api/app/deduct-credit`, `/api/app/download`.

### Windows App (máy khách)

- Portable zip + `Chay-App.bat` — toàn bộ ASR → MT → TTS → render trên máy khách.
- Đăng nhập cùng tài khoản web; trừ phút qua API (idempotent `job_id`).
- Cookies Douyin + Gemini BYOK lưu local.

### Billing

| Mục | Giá trị |
|-----|---------|
| Đơn vị | 1 credit = 1 phút nguồn |
| Làm tròn | `max(1, ceil(duration_s/60))` |
| Free | 10 phút / tài khoản mới |
| Gói | 50k→30 · 100k→70 · 200k→160 phút |

## Việc vận hành

1. Redeploy Render (Dockerfile có `WEB_PIPELINE_ENABLED=0`).
2. Chạy `scripts/supabase_migrate_minutes.sql` trên Supabase.
3. Build frontend + redeploy Vercel.
4. Đóng gói lại App zip khi cần phát hành.

## Cấm

- Không mở lại Whisper/pipeline nặng trên Free Render làm sản phẩm chính.
- Không commit cookies / API keys.
- Không đánh dấu feature xong nếu chưa test.
