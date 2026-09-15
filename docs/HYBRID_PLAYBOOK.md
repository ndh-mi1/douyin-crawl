# HYBRID PLAYBOOK — CẨM NANG VẬN HÀNH WEB MVP & WINDOWS APP

Tài liệu hướng dẫn kiến trúc, chính sách vận hành và kỹ thuật của hệ sinh thái Hybrid (Dịch & Lồng tiếng Douyin).

---

## 1. TỔNG QUAN HAI ĐƯỜNG (WEB VS APP)

Người dùng khi truy cập trang landing sẽ thấy **hai lựa chọn rõ ràng**:

| Tiêu chí | Đường A: Dùng trên Web | Đường B: Tải App Windows |
|---|---|---|
| **Môi trường chạy** | Server của chủ tool (PC host / VPS) | PC của khách hàng (Local) |
| **Hàng đợi** | Xếp hàng tuần tự (**Concurrency = 1 worker**) | **Không chờ đợi** — chạy ngay lập tức |
| **Cài đặt** | Không cần cài đặt gì, mở web là dùng | Cần môi trường: Python, FFmpeg, Playwright |
| **API Key & Cookie** | Dùng key server (Gemini cascade / Edge TTS) | Khách tự nạp `GEMINI_API_KEY` & Cookie Douyin (lưu tại máy khách) |
| **Giới hạn clip** | Video < 180 giây (3 phút) | Video < 180 giây (3 phút) |
| **Lưu trữ file** | Tải về trong **24 giờ**, sau 24h tự xóa trên server | Lưu vĩnh viễn trực tiếp trong `output/` máy khách |
| **Tài khoản / Credit** | Dùng chung số dư PayOS | Dùng chung số dư PayOS |

---

## 2. CHÍNH SÁCH CREDIT & THANH TOÁN (PAYOS)

### 2.1. Tách bạch Free Trial và Credits mua
Hệ thống quản lý tài khoản (`temp/accounts.json`) tách riêng biệt 2 trường dữ liệu:
- `free_remaining: int` (mặc định = 1 khi tạo tài khoản mới): Chỉ dùng cho lượt trải nghiệm miễn phí ban đầu.
- `credits: int` (mặc định = 0): Chỉ tăng khi webhook PayOS xác nhận giao dịch thành công.
- `free_used: bool`: Đánh dấu đã tiêu thụ lượt miễn phí hay chưa.

**Thứ tự trừ khi xử lý job:**
1. Nếu `free_remaining > 0`: Trừ `free_remaining` trước, ghi nhận `free_used = true`.
2. Nếu `free_remaining == 0`: Kiểm tra `credits >= 1`. Nếu đủ, trừ 1 credit. Nếu không đủ, yêu cầu nạp thêm qua PayOS.

### 2.2. Bảng giá gói Credit (PayOS)
- **Gói 50.000 VNĐ:** Cộng 20 credit (~2.500 đ / clip)
- **Gói 100.000 VNĐ:** Cộng 50 credit (~2.000 đ / clip)
- Giao dịch thực hiện qua cổng VietQR PayOS, tự động kích hoạt số dư qua Webhook có xác thực chữ ký HMAC-SHA256 (`PAYOS_CHECKSUM_KEY`).

### 2.3. Quy tắc trừ credit
- **Trên Web:** Chỉ trừ credit khi job đạt trạng thái `done` thành công. Nếu job thất bại (`error`), credit được giữ nguyên.
- **Trên App:** Client App gọi API `POST /api/app/deduct-credit` gửi kèm `account_token` và `job_id`.
  - Server đảm bảo tính **idempotent**: Ghi nhận danh sách `processed_job_ids`. Nếu một `job_id` đã trừ rồi thì các lần gọi lại không trừ thêm credit.

---

## 3. RỦI RO ANTI-ABUSE LƯỢT FREE (MVP VS TƯƠNG LAI)

- **Giai đoạn MVP (Hiện tại):**
  - Nhận diện tài khoản qua `token` lưu tại trình duyệt (`localStorage`).
  - *Rủi ro đã lường trước:* Khách hàng có thể xóa dữ liệu duyệt web hoặc mở tab ẩn danh để nhận thêm lượt miễn phí.
  - *Đánh giá rủi ro:* Với lượng khách ban đầu còn ít, việc để luồng trải nghiệm mượt mà không rào cản quan trọng hơn. Hạn mức hàng đợi Web 1 worker và trần clip <180s tự động giới hạn thiệt hại tài nguyên.
- **Giai đoạn sau (Khi quy mô tăng):**
  - Siết chặt bằng xác thực số điện thoại qua OTP Zalo/SMS hoặc đăng nhập Google OAuth.
  - Kết hợp Browser Fingerprint (Canvas/Audio/WebGL) và giới hạn IP rate-limit.

---

## 4. YÊU CẦU MÁY KHÁCH CHO BẢN WINDOWS APP

Khi khách chọn tải App về máy cá nhân, landing page và hướng dẫn phải ghi rõ cấu hình yêu cầu:
1. **Hệ điều hành:** Windows 10 / 11 64-bit.
2. **Phần mềm nền tảng:**
   - Python 3.11 hoặc 3.12.
   - FFmpeg (đã thêm vào Windows PATH).
   - Playwright Chromium (`python -m playwright install chromium`) để quét danh sách video Douyin.
3. **Tài nguyên người dùng:**
   - File cookie Douyin của tài khoản khách (`temp/douyin_cookies.txt`).
   - `GEMINI_API_KEY` của khách (nhập trên giao diện App, lưu tại máy khách trong `temp/local_secrets.env`, tuyệt đối không gửi về máy chủ).
   - Token tài khoản PayOS (được cấp trên Web để liên kết số dư credit).

---

## 5. ĐIỀU KHOẢN MIỄN TRỪ TRÁCH NHIỆM (DISCLAIMER)

Trước khi submit bất kỳ video nào trên Web, người dùng bắt buộc phải tích chọn:
> *"Tôi cam kết tự chịu toàn bộ trách nhiệm pháp lý về bản quyền và nội dung video được xử lý qua công cụ này."*
Cờ `disclaimer_accepted: true` được lưu kèm bản ghi job.
