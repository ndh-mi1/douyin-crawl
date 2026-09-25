# TODO

Keep tasks granular. Never mark complete without verification recorded in `PROGRESS.md`.

## NOW — KẾ HOẠCH BÀN GIAO & 5 ƯU TIÊN TỐI THƯỢNG ĐƯA SẢN PHẨM RAO BÁN

### [ƯU TIÊN 1] Hoàn Thiện & Khóa Chặt Tool Core (Tool Dịch Lẻ — Golden Baseline Bất Biến)
- [ ] Đồng bộ hóa tham số `gemini_model` (`gemini-3.6-flash` / `gemini-3.1-flash-lite`) từ UI Dịch lẻ qua `webui.py` -> `core/pipeline.py` -> `core/translator_gemini.py`.
- [ ] Khóa chặt luồng video chuẩn: Ingest Douyin/MP4 -> Whisper ASR -> Gemini Polish -> Edge TTS NamMinh -> Ducking 22% -> Subtitle căn giữa dải mờ -> Capsule Watermark -> Hardware-accelerated Render (QSV/NVENC/CPU) -> Reels Splitter & Thumbnail.
- [ ] Xác nhận toàn bộ 134+ test cases cốt lõi chạy 100% PASSED.

### [ƯU TIÊN 2] Rà Soát Bảo Mật Toàn Diện (Chống Lộ API, Mật Khẩu, Git Hygiene)
- [ ] Cập nhật `.gitignore` và `frontend/.gitignore`: Loại trừ triệt để `bin/` (FFmpeg ~222MB, ffprobe ~222MB), `frontend/node_modules/`, `frontend/.next/`, `frontend/out/`, `*.zip`, `dist/**`.
- [ ] Kiểm tra cô lập 100% biến môi trường nhạy cảm: `PAYOS_*`, `SUPABASE_*`, `GEMINI_API_KEY` chỉ lưu trong `.env` / Render dashboard, không commit lên Git.
- [ ] Quét toàn bộ codebase xác nhận không còn bất kỳ hardcoded secrets hay token nhạy cảm nào.

### [ƯU TIÊN 3] Đóng Gói & Triển Khai Cloud (Vercel Frontend + Render Backend + Supabase Persistence + PayOS)
- [ ] **Render Backend Container**: Viết `Dockerfile` Debian-slim (FFmpeg, Python 3.11, requirements), cập nhật `webui.py` nhận diện `$PORT` và `HOST=0.0.0.0`, tạo file `render.yaml`.
- [x] **Douyin cloud ingest cookies**: bootstrap `DOUYIN_COOKIES_B64`/`CONTENT` → `temp/douyin_cookies.txt`; browser CDN intercept; redeploy + set secret trên Render (2026-09-25).
- [ ] **Supabase Database Persistence**: Kích hoạt `core/account_supabase.py` khi có cấu hình Supabase URL & Service Key, đảm bảo tài khoản, credit và đơn hàng PayOS lưu vĩnh viễn không bị xóa khi Render restart.
- [ ] **Vercel Frontend**: Cấu hình proxy rewrite `frontend/vercel.json` (`/api/:path*` -> Render backend) và hỗ trợ `NEXT_PUBLIC_API_URL` trong `frontend/src/lib/api.ts`.
- [ ] **PayOS Production Webhook**: Khai báo Webhook URL trên Render với HMAC-SHA256 signature verification + Realtime API polling dự phòng mỗi 3 giây.
- [ ] **Chiến Lược Phễu**: Web Cloud làm Showroom/Demo 1 clip miễn phí (tối đa 3 phút) để chuyển đổi khách mua bản Windows App.

### [ƯU TIÊN 4] Đóng Gói Bản Windows App Lần Cuối — Bảo Mật Mã Nguồn (.pyc) & Onboarding Kit
- [ ] Nâng cấp `scripts/package_windows_app.py`: Dùng `compileall` biên dịch toàn bộ `.py` sang bytecode `.pyc` (legacy in-place) và **xóa sạch 100% file `.py` mã nguồn gốc** khỏi bản nén phát hành.
- [ ] Đóng gói sẵn `bin/ffmpeg.exe`, `bin/ffprobe.exe` và tối ưu `Chay-App.bat` chạy trực tiếp từ bytecode `webui.pyc`.
- [ ] Tạo file tài liệu người dùng đính kèm trong Zip: `HUONG-DAN-SU-DUNG.txt` (Zero-setup guide: tải giải nén, nhấp đúp `Chay-App.bat`, dán link video, cách lấy Gemini API key cá nhân 0đ).
- [ ] Đóng gói file zip hoàn chỉnh: `dist/douyintrans-App-Windows.zip`.

### [ƯU TIÊN 5] Tinh Chỉnh UI/UX, Bảng Giá, Sales Kit & Test Tay Hoàn Tất Thương Mại
- [ ] Biên dịch lại bản tĩnh Next.js (`npm run build`).
- [ ] Tinh chỉnh bảng giá minh bạch: Dùng thử (0đ / 1 clip), Phổ thông (50k / 20 clip), Tiết kiệm (100k / 50 clip).
- [ ] Chuẩn bị Sales Kit: Hướng dẫn tạo video so sánh Before/After split-screen 15s để đăng bài quảng bá.
- [ ] Test tay (manual test) toàn diện mọi luồng thao tác: Đăng ký -> Nạp VietQR thật -> Dán link dịch -> Tải MP4 -> Quản lý kho video.
- [ ] Nghiệm thu toàn diện và hoàn tất sẵn sàng đem đi rao bán.

---

### Phase 19.0 — Redesign UX/UI Workspace / Dịch Lẻ (Simple by Default → Advanced when Needed) (HOÀN THÀNH)
- [x] **Header & User Bar**: High-contrast Credit badge (`68 CREDIT` hoặc `F/CR`), nút `+ Nạp` phát quang Electric Lime kèm icon `Zap`, email nhỏ gọn `text-[11px] text-muted`, cảnh báo amber khi credits = 0 (2026-09-13).
- [x] **Card 01 // Video Nguồn**: Hỗ trợ 2 tabs `Dán Link` & `Upload MP4` (kéo thả drag-drop), textarea hỗ trợ dán nhiều link kèm bộ đếm `${count} / 5 video`, danh sách card video nhận diện với badge "Sẵn sàng" và nút xóa từng item / xóa tất cả (2026-09-13).
- [x] **Card 02 // Tùy Chỉnh Video**: 3 thiết lập cốt lõi dạng segmented pills (Giọng đọc, Phong cách đọc, Kiểu phụ đề); 3 khay nâng cao collapsible thu gọn mặc định (+ Thêm thương hiệu, + Vùng che sub, ⚙ Nâng cao AI & API Key) (2026-09-13).
- [x] **Trực quan hóa BadgePositionSlider & SubtitleCoverSlider**: Canvas 9:16 tương tác trực quan, 5 vị trí preset badge 1-click, 3 preset dải mờ che sub 1-click, ẩn thông số kỹ thuật thô vào khay chi tiết (2026-09-13).
- [x] **Minh Bạch Chi Phí & Action Bar**: Thẻ tóm tắt số lượng video, credit sử dụng, số dư còn lại; checkbox cam kết trách nhiệm; nút CTA linh hoạt theo ngữ cảnh; sticky bottom bar trên mobile (2026-09-13).
- [x] **Tiến Trình 6 Bước & Kết Quả**: Pipeline trực quan 6 bước, thông báo hàng chờ, xử lý lỗi an toàn hoàn credit tự động, màn hình hoàn tất 9:16 player + tải MP4/Cover + cảnh báo xóa 24h (2026-09-13).
- [x] **Kiểm thử & Đóng gói**: Biên dịch tĩnh Next.js 10/10 trang thành công; 27/27 webui tests passed; đóng gói `dist/douyintrans-App-Windows.zip` (205.87 MB) (2026-09-13).

### Phase 18.9 — Tối Ưu Landing Page Đạt Chuẩn Conversion 9/10 & Copywriting Outcome-First (HOÀN THÀNH)
- [x] **Hero Outcome-First**: Headline "Biến Video Douyin Tiếng Trung Thành Video Tiếng Việt", 3 bảo chứng (1 video dùng thử miễn phí, Không cần cài đặt, Tự động xử lý & xuất MP4), CTA chính nổi bật "Vào Tool Workspace" / "Dùng Thử 1 Video Miễn Phí", phụ "Tải App Windows" (2026-09-13).
- [x] **Live Demo Sales Proof**: Gắn nhãn Before -> After, trình phát 9:16 phong cách điện thoại, 4 bento điểm nhấn kết quả thực tế (NamMinh Neural, Ducking 22%, căn giữa dải mờ, capsule badge) (2026-09-13).
- [x] **Quy Trình 3 Bước [MỚI]**: Thêm section `#how-it-works` (01 Tải/nhập video, 02 AI tự xử lý, 03 Nhận video MP4) (2026-09-13).
- [x] **Viết lại 4 Features hướng tới lợi ích**: 01 // AI TRANSLATION, 02 // VOICE & AUDIO, 03 // SUBTITLE, 04 // CREATOR WORKFLOW (2026-09-13).
- [x] **So Sánh Web vs Windows App khách quan**: Đầy đủ 5 gạch đầu dòng trung thực cho mỗi nền tảng, xóa bỏ tuyên bố "bảo mật 100%" (2026-09-13).
- [x] **Bảng Giá & Quy Tắc Nạp Credit**: Thêm biểu ngữ `1 CREDIT = 1 VIDEO XỬ LÝ HOÀN CHỈNH` (Web tối đa 180s, chỉ trừ khi thành công), làm nổi bật gói 50.000đ (20 credits) (2026-09-13).
- [x] **Câu Hỏi Thường Gặp (FAQ) [MỚI]**: Thêm section `#faq` với accordion 6 câu hỏi thực tế (độ dài video, bảo vệ credit, 24h xóa file, API Gemini, cài đặt Windows App, thanh toán VietQR) (2026-09-13).
- [x] **Cam Kết Vận Hành & Quyền Lợi**: Văn phong chuẩn mực, không dùng "tuyệt đối" / "zero leak" (2026-09-13).
- [x] **Navbar & Đóng Gói App**: Bổ sung anchor link `#how-it-works` và `#faq`, nút CTA "Dùng Thử Miễn Phí"; biên dịch tĩnh 10/10 trang Next.js và đóng gói `dist/douyintrans-App-Windows.zip` (205.86 MB) (2026-09-13).

### Phase 18.8 — Chuẩn Hóa & Đồng Bộ Toàn Diện Hệ Thống Card UI Industrial Editorial (HOÀN THÀNH)
- [x] Khai báo token màu `card` chuẩn `#131C18` trong `tailwind.config.ts` (2026-09-13).
- [x] Chuẩn hóa `.card-spotlight`, `.bento-tile`, `.surface-card`, `.card-featured-glow` (2026-09-13).
- [x] Loại bỏ hiệu ứng bàn cờ lệch tông trên Landing page, đồng bộ 100% card UI sang dark surface (2026-09-13).

### Phase 18.6 — Tách "Quản Lý Kênh" (/kenh) & "Kho Video" (/kho-video) Độc Lập (HOÀN THÀNH)
- [x] **Tách điều hướng Navbar 3 phân hệ độc lập**: `Dịch link lẻ` (`/dich-le`), `Quản lý kênh` (`/kenh`), `Kho video` (`/kho-video`) (2026-09-12).
- [x] **Quản lý kênh chuẩn Brand Profile / Folder Preset**: Loại bỏ bot scraper cá nhân phụ thuộc captcha/cookie; kênh hoạt động như folder thương hiệu chứa sẵn Avatar, Tên @handle, Giọng đọc, Sub ASS, Dải mờ che sub, Gemini key riêng (2026-09-12).
- [x] **Kho video thành phẩm độc lập (/kho-video [NEW])**: Giao diện gallery xem trước 9:16, bộ lọc theo kênh & chưa phân loại, tìm kiếm realtime, tải MP4, tải ảnh bìa, tải các đoạn cắt Reels băm 3-90s, 1-click Copy Caption & Hashtag viral chuẩn SEO, chuyển kênh và xóa video (2026-09-12).
- [x] **1-Click Dịch theo Kênh trên Workspace Dịch Lẻ**: Dropdown chọn Kênh tại Bước [02] tự động nạp Avatar, Tên @handle, Giọng đọc, Dải mờ; hỗ trợ query param `?channel_id=...` điều hướng trực tiếp từ Quản lý kênh (2026-09-12).
- [x] **Backend API chuyển kênh & dọn dẹp video**: `POST /api/library/{job_id}/move`, `DELETE /api/library/{job_id}`, lọc kênh `GET /api/library?channel_id=...`, tự động gắn video vào kênh khi render xong (2026-09-12).
- [x] **Biên dịch tĩnh Next.js & Kiểm thử tự động**: Prerender 10/10 trang tĩnh với Suspense boundary, 100% 27/27 webui tests và 25/25 channel tests passed (2026-09-12).

### Phase 18.7 — Chuẩn Hóa Thương Hiệu douyintrans, Thiết Kế Logo Mới & Hoàn Thiện Giao Diện (HOÀN THÀNH)
- [x] **Thiết kế lại Logo nhận diện thương hiệu mới cho `douyintrans`**: Tạo component SVG `BrandLogo.tsx` phong cách Industrial Editorial kết hợp sóng âm thanh dịch thuật và playhead chevron; viết script `generate_brand_assets.py` sinh `assets/app.ico`, `assets/app.png`, `frontend/public/icon.png`, `favicon.ico` (2026-09-12).
- [x] **Đồng nhất tên thương hiệu chính thức `douyintrans`**: Cập nhật toàn bộ Navbar, Footer, Title layout metadata (`douyintrans — Nền Tảng Dịch & Lồng Tiếng Video Douyin Chuẩn Xịn`), Landing Page hero, Điều khoản dịch vụ (`/terms`), Chính sách bảo mật (`/privacy`), Chính sách hoàn tiền (`/refund`), AuthModal, PayOSModal và launcher Windows `Chay-App.bat` (2026-09-12).
- [x] **Cắt tỉa văn bản & Placeholder**: Rà soát, dọn dẹp các dòng hướng dẫn rườm rà, chuẩn hóa các nhãn thao tác trực diện trên các trang `/dich-le`, `/kenh`, `/kho-video` (2026-09-12).
- [x] **Rà soát toàn diện Router & Liên kết**: Kiểm thử xác nhận 11/11 endpoints (`/`, `/dich-le`, `/kenh`, `/kho-video`, `/terms`, `/privacy`, `/refund`, `/icon.png`, `/apple-icon.png`, `/favicon.ico`, `/api/app/download`) trả về HTTP 200 OK; Next.js prerender 10/10 trang tĩnh thành công không lỗi (2026-09-12).
- [x] **Đóng gói phiên bản Windows App chính thức**: `dist/douyintrans-App-Windows.zip` (205.8 MB) mang đầy đủ nhận diện thương hiệu mới và icon cập nhật (2026-09-12).

### Phase 18.5 — Hoàn Thiện Tool Dịch Lẻ (Golden Baseline) & Đóng Gói Windows App (HOÀN THÀNH)
- [x] **Gắn Video Mẫu Đầu Ra Thực Tế Lên Landing Page** — Tích hợp trình phát video 9:16 phong cách điện thoại kèm poster bìa phát trực tiếp video vừa render (`dy_7679664481349176616_vi.mp4`), kèm bảng thông số kỹ thuật (NamMinh Neural, Ducking 22%, sub căn giữa thanh mờ, capsule badge) và nút điều hướng nhanh trên Navbar (2026-09-11)
- [x] **Đóng gói hoàn thiện Tool Dịch Lẻ & chuẩn mực hóa Pipeline cốt lõi** — Đóng gói zip tự chạy (`Douyin-Vi-App-Windows.zip`) kèm FFmpeg & auto-install requirements; xác lập Dịch Lẻ là Golden Baseline để mọi tính năng (Kênh, Batch, Reels, API) mở rộng trực tiếp từ đây (2026-09-11)
- [x] **Tự động căn phụ đề tiếng Việt nằm gọn trong thanh mờ** — Tự tính toán `margin_v` theo tọa độ `cover_top` và `cover_bottom` để chữ phụ đề luôn nằm chính giữa dải mờ che sub Trung, tự co giãn cỡ font khi thanh mờ hẹp (2026-09-11)
- [x] **Xóa bỏ hoàn toàn cơ chế tạm dừng duyệt bản dịch (pause_for_review)** — Đổi mặc định `pause_for_review` thành `false`, ép `pause_flag = False` ở toàn bộ endpoint webui và form frontend, pipeline chạy tự động liền mạch 100% từ đầu tới khi xuất file MP4 hoàn chỉnh (2026-09-11)
- [x] **Xóa bỏ hoàn toàn cơ chế tự động cào 3 video khi mở webui** — Gỡ `_feed_scheduler_startup` khỏi FastAPI, tắt `FEED_SCHEDULER_ENABLED = False`, tắt `enabled: false` trong feed config để máy tập trung 100% tài nguyên cho test tool Dịch lẻ (2026-09-11)
- [x] **Chuẩn hóa duy nhất 1 thanh mờ & sửa phụ đề tiếng Việt** — Xóa bỏ cơ chế phủ kép `split=3` chồng 2 dải mờ gây đè ngấn; chuẩn hóa filter `split=2` cho 1 thanh mờ chuẩn xác theo thanh trượt kéo thả; sửa triệt để lỗi ký tự gạch chéo `\` ở cuối câu phụ đề tiếng Việt (2026-09-10)
- [x] **Dọn dẹp mã nguồn & tập tin rác cũ** — Xóa các ảnh test tạm và script cũ không còn dùng, 314/314 unit/integration tests PASSED 100% (2026-09-12)
- [x] **Tính toán chi phí Token Economics & BYOK Gemini** — Lượng token tiêu thụ ~1.500 token/clip (~5,3 VNĐ/clip paid hoặc 0đ free tier); cơ chế fallback đa tầng tự động chuyển Cascade MT khi hết token (2026-09-12)

### Phase 19 — Cloud Production Deployment & Commercial Compliance (IN PROGRESS)
- [x] **Giai đoạn 1: Supabase Database Driver & Auth Sync** — Tạo migration SQL (`accounts`, `payos_orders`, `jobs`, RPC `consume_credit_atomic`), triển khai Supabase REST Client trong `core/account_supabase.py` với cơ chế Dual-driver (Supabase khi có env / JSON khi local) và đồng bộ trực tiếp GoTrue Admin API (`/auth/v1/admin/users`) (2026-09-07)
- [ ] **Giai đoạn 2: Cấu hình Vercel Frontend** — Hỗ trợ `process.env.NEXT_PUBLIC_API_URL` trong `frontend/src/lib/api.ts` để Next.js gọi sang Render backend khi tách domain.
- [ ] **Giai đoạn 3: Container hóa Backend cho Render** — Viết Dockerfile tối ưu (Python 3.11, FFmpeg, faster-whisper, Playwright dependencies), thiết lập Render Web Service + background job worker.
- [x] **Giai đoạn 4: Trang Pháp Lý & Tin Cậy Thương Mại** — Xây dựng đầy đủ:
  - Điều khoản dịch vụ (`/terms` - Terms of Service & Copyright/DMCA disclaimer) (2026-09-07)
  - Chính sách bảo mật (`/privacy` - Privacy Policy & TTL 24h auto-deletion) (2026-09-07)
  - Chính sách hoàn tiền (`/refund` - Refund Policy & Success-only credit protection) (2026-09-07)
  - Khối thông tin liên hệ / Hỗ trợ khách hàng (Email, Hotline/Zalo/Telegram, Cam kết vận hành) ở Footer và Landing page (2026-09-07)
  - Nâng cấp UX Form Auth (`frontend/src/components/AuthModal.tsx`): ẩn/hiện mật khẩu, checklist realtime, confirm password realtime, liên kết Terms & Privacy bắt buộc, gợi ý đăng nhập thông minh khi email đã tồn tại (2026-09-07)
- [x] **Giai đoạn 5: Tích hợp PayOS Live Keys & Polling Fallback** — Đã tích hợp bộ key PayOS thật (Client ID, API Key, Checksum Key), kết nối thành công tài khoản NGUYEN DINH HUY, kích hoạt dual-mode: Polling thời gian thực (chạy ngay trên localhost) và Webhook HMAC-SHA256 (cho Production) (2026-09-13)


### Phase 18 — Next.js Frontend & App Hardening
- [x] **Chuyển đổi 100% Next.js** — Xóa hoàn toàn `webui_static/index.html`, FastAPI phục vụ tĩnh từ `frontend/out/` (2026-09-05)
- [x] **Hệ thống hiệu ứng ánh sáng Luminous Glow** — Glow buttons, Spotlight cards, Ambient background auras (2026-09-05)
- [x] **Cắt bớt text thừa, rườm rà** — Tinh gọn Landing, Workbench, Channel manager (2026-09-05)
- [x] **Bảo mật mã nguồn App Windows** — Biên dịch `.py` -> `.pyc`, loại bỏ `scripts/` dev tools khỏi zip phát hành (2026-09-05)
- [x] **Logo nhận diện mới** — Thiết kế monogram "DT" phong cách Industrial Editorial (2026-09-05)
- [x] **Sửa lỗi Logout race condition** trong AuthContext (2026-09-05)

### Phase 17 — Hybrid Web MVP + Windows App & PayOS
- [x] **Bước 0: Purge dữ liệu cá nhân** — dọn sạch output, jobs, temp douyin, feed config/state, input (2026-09-05)
- [x] Cập nhật tài liệu: `docs/PROGRESS.md`, `docs/PROJECT_PLAN.md`, `docs/HYBRID_PLAYBOOK.md`, `docs/TODO.md`
- [x] **Giai đoạn 1: Duration Gate < 180s** — từ chối sớm metadata Douyin trước khi tải + kiểm tra duration sau tải/upload (2026-09-05)
- [x] **Giai đoạn 2: Che sub kéo thả** — `cover_top` / `cover_bottom` (0–1) trên preview và backend FFmpeg filter (2026-09-05)
- [x] **Giai đoạn 3: Web Queue (1 worker) + TTL 24h + Free 1 + Account stub** — tách `free_remaining` vs `credits`, disclaimer bắt buộc (2026-09-05)
- [x] **Giai đoạn 4: PayOS Credit** — gói 50k (20 clip) & 100k (50 clip), webhook HMAC-SHA256, trừ credit khi done (Web) & idempotent theo job_id (App) (2026-09-05)
- [x] **Giai đoạn 5: Polish backup cascade** — Gemini Flash → Flash-Lite → Groq/OpenRouter :free → MT (2026-09-05)
- [x] **Giai đoạn 6: Windows App** — client settings (key Gemini riêng, cookies local), check license & trừ credit qua API (2026-09-05)
- [x] **Giai đoạn 7: Landing 2 đường** — chọn rõ "Dùng trên Web (xếp hàng)" vs "Tải App Windows (chạy máy bạn, không chờ)" (2026-09-05)

- [x] **Truy nguyên lô 6 clip mất 426,1 phút** — 397,5 phút là máy ngủ (Modern Standby), không phải pipeline chậm. Đã thêm `core/keep_awake.py` và bọc `run_channel_feed` (2026-08-30)
- [x] **User đặt Windows không tự ngủ khi chạy lô** — `powercfg /query SCHEME_CURRENT SUB_SLEEP` xác nhận "Sleep after" AC = 0 (2026-08-30)
- [x] Chạy lại một lô 6 clip sau khi đã chặn ngủ — **30,7 phút** cho 6 clip (5,1 phút/clip), 0 khoảng trống ≥ 600 s, 0 event Kernel-Power 506/507, cả 6 MP4 đạt (2026-08-30)
- [ ] `scripts/analyze_batch_log.py` đọc được log UTF-16 (`Tee-Object` ghi UTF-16LE nên phải chuyển sang UTF-8 thủ công)
- [x] Dải che sub gốc: nâng 0.33 (dọc) / 0.16 (ngang) + viền chuyển tiếp — user chọn che hết (2026-08-30)
- [x] **Song song hoá pipeline + encoder GPU** — Edge TTS 4 luồng, render `h264_qsv`, feed 2 clip cùng lúc. Clip 71 s: 439 s → 309 s; 90 clip ≈ 5,9 giờ (2026-08-30)
- [ ] **Nâng driver NVIDIA lên 610+ để dùng `h264_nvenc`** — driver 576.52 chỉ cấp nvenc API 13.0, FFmpeg 9.0 đòi 13.1. Nâng xong xoá `temp/encoder_probe.json`
- [ ] **Cắt thời gian ASR** — nay chiếm 179 s/clip (58%). Hoặc cài CUDA/cuBLAS 12, hoặc thử `WHISPER_MODEL=small` rồi nghe so sánh
- [ ] Đo mức `FEED_CONCURRENCY=3` khi máy rảnh RAM (lúc đo chỉ còn ~2,9 GB trống)
- [ ] Cào theo **từ khoá/hashtag** Douyin (hiện chỉ theo URL kênh và URL video)
- [x] **Băm video dài thành clip ngắn + chuẩn hoá 9:16** — `core/splitter.py`, cắt theo khoảng lặng giữa cue, mặc định bật; kiểm chứng 4 clip 91,8–112,6 s ra 8 đoạn đạt chuẩn Reels, không mốc nào cắt giữa câu (2026-08-31)
- [x] **Ảnh bìa tự sinh** — `core/thumbnail.py`, Pillow, tự xuống dòng theo bề rộng chữ, font kiểm tra thật là dựng được dấu; tự xem 4 ảnh, không có ô vuông (2026-08-31)
- [ ] Kiểm chứng nhánh `pad` 9:16 trên một clip **ngang** thật (hiện chỉ có test; clip của kênh đều đã 720×1280)
- [ ] Chạy một lô feed thật để xem khâu `publish` hoạt động trong pipeline đầy đủ
- [ ] Làm mờ watermark/logo Douyin chạy quanh khung (chưa có)
- [ ] **Đổi model Gemini chính sang Flash-Lite nếu chạy nhiều kênh** — `gemini-3.6-flash` free chỉ 20 request/ngày; 30 kênh × 3 clip ≈ 90 request
- [x] Xuất lại lô 6 clip Kiến Thức Nhân Loại bằng dải che mới — cả 6 file kiểm chứng đạt (2026-08-30)
- [x] Xem thử MP4 mới để chỉnh cỡ/độ mờ tag kênh — tag `@kienthucnhanloai` ở mép trên đọc rõ, không bị dải che ăn vào, giữ nguyên cỡ (2026-08-30)
- [ ] Quyết định có gắn tag cho clip không thoại không (hiện copy nguyên bản, gắn tag = encode lại)
- [ ] User xem `output/nhanh_fast_sach.mp4` — preset Nhanh sau khi gỡ rò ngữ cảnh MT, sub không còn lặp câu trước
- [ ] User listen-check `output/xin_quality.mp4` (clip 71 s, preset Xịn, mix đè đã vá)
- [ ] Chạy lại preset Xịn để xem MT sạch + Gemini cho kết quả tốt tới đâu (bản Xịn hiện tại dịch trên MT còn rò ngữ cảnh)
- [x] **Song song hoá Edge TTS** — `asyncio.Semaphore(TTS_EDGE_CONCURRENCY=4)`; 10 câu từ 33,6 s xuống 2,9 s; khâu TTS của clip 71 s từ 129 s xuống 32 s (2026-08-30)
- [x] Encoder GPU khi máy có — thăm dò thật rồi chọn `h264_qsv` (NVENC hỏng vì driver cũ); render clip 71 s từ 90 s xuống 60 s (2026-08-30)
- [ ] Chạy lại 2 job hỏng: `20260828_191345` (Gemini NameError) và `20260828_192314` (clip câm)
- [ ] Nghe kiểm chứng dub đã bám thoại gốc sau khi vá trôi nhịp (Gemini ngân sách ký tự + bỏ rate -5% + tempo bắt kịp) — mô phỏng còn +0.35 s
- [ ] Cấu hình `GEMINI_API_KEY` + thêm kênh trên `#/kenh`, chạy thử 1 ngày

## Quy mô nhiều kênh (mở 2026-08-28)

- [x] Feed đa kênh (tối đa 5), mỗi kênh con trỏ riêng, lỗi cô lập theo kênh, chạy preset Xịn — 2026-08-28
- [x] UI xoay quanh kênh: landing `#/kenh` là menu thẻ kênh (+ Thêm kênh) → `#/kenh/<id>` có tool riêng, hàng đợi, MP4 kèm nút Tải; `#/dich-le` cho link lẻ — 2026-08-28
- [x] Mỗi kênh có cấu hình riêng (tên, clip/ngày, âm thanh, preset, Gemini) + API `/api/channels` — 2026-08-28
- [x] Sửa "Unsupported URL" khi lấy danh sách kênh: yt-dlp bỏ extractor trang user → liệt kê bằng Chromium/Playwright đọc JSON của chính trang — 2026-08-29
- [x] Lọc ảo giác Whisper trên clip chỉ có nhạc ("Nhóm phụ đề tiếng Trung"); clip không lời → xuất video gốc — 2026-08-29
- [x] Video của kênh nào chỉ hiện ở trang kênh đó; trang «Dịch link lẻ» chỉ hiện video lẻ — 2026-08-29
- [x] Job kẹt "đang chạy 95%" sau khi restart Web UI → hook startup tự đánh dấu `done` (file xem được) hoặc `error` — 2026-08-29
- [ ] Xác minh bộ lọc trên clip có **lời bài hát** (không khớp mẫu credit, chỉ dựa `no_speech_prob`)
- [ ] Gán kênh cho job cũ (job trước 2026-08-28 thiếu `feed_channel_id` nên không hiện trong trang kênh)
- [ ] **Chạy thử thật 5 kênh Douyin** rồi nghe/xem output trước khi mở rộng
- [ ] Nâng trần kênh (`FEED_MAX_CHANNELS`) sau khi 5 kênh chạy ổn
- [x] Chạy song song nhiều job — `FEED_CONCURRENCY=2` (đo: 2 clip 380 s so với 496 s tuần tự) (2026-08-30)
- [ ] Auto upload Facebook Reels — cần page access token dài hạn + App Review; **chưa bắt đầu**
- [ ] Ngân sách Gemini: 1 request/clip ngắn, 2/clip dài → 90–180 req/ngày, free tier Flash 250 req/ngày và 10 req/phút. Không phải nút thắt nhưng cần đếm và dừng mềm khi chạm trần

## Rút ra từ rà soát tool reup khác (2026-08-30) — xếp theo giá trị trên công sức

Nguồn: `docs/REFERENCE_AUDIT.md`, mục `rin11234/tool-reup-video-trungquoc` và "DORO".
Chưa làm cái nào; đây là danh sách ứng viên, không phải cam kết.

- [x] **Ảnh bìa / thumbnail tự sinh** — làm xong 2026-08-31 (`core/thumbnail.py`)
- [x] **Băm video dài thành clip ngắn + chuẩn hoá 9:16** — làm xong 2026-08-31
      (`core/splitter.py`); cắt theo mốc cue của `subs.ass`, không cắt mù
- [ ] **Nhiễu khung chống trùng lặp bản quyền** — lệch sáng/tương phản nhẹ, crop-zoom vài
      phần trăm, cắt 0,5–1 giây đầu/cuối. Chi phí: thấp, gộp vào lệnh FFmpeg render sẵn có.
      Rào cản: **không** dùng `mirror_x` (lật chữ Hán trên khung) và không blur toàn khung
- [ ] **Cào theo từ khoá/hashtag Douyin** — mở rộng nguồn clip. Chi phí: cao, phải thêm
      chiến lược mới trong `strategies/browser.py`. Rào cản: captcha, không có extractor
      yt-dlp, phải tôn trọng nhịp gọi
- [ ] **Làm mờ watermark/logo Douyin chạy quanh khung** — chi phí cao (phải dò vị trí logo
      theo thời gian). Rào cản: che tĩnh thì lộ, che động thì tốn CPU
- [ ] **Lên lịch đăng Facebook Reels qua Graph API** — *có thật, API hỗ trợ*:
      `POST /{page_id}/video_reels`, `upload_phase=START`/`FINISH`,
      `video_state=SCHEDULED` + `scheduled_publish_time`. Rào cản thật: cần Page access
      token dài hạn, quyền `pages_manage_posts`/`publish_video`, **App Review** và
      **Business Verification**; trần **30 reel/24 giờ mỗi Page**; video phải 3–90 giây,
      24–60 fps. Đây là lý do việc băm clip 9:16 phải làm trước
- [ ] **Bình luận tự động vào bài của Page** — có thật:
      `POST /{page_post_id}/comments` với quyền `pages_manage_engagement`. Chi phí thấp
      *sau khi* đã có App Review
- [ ] ~~Ghim bình luận affiliate tự động~~ — **Graph API không hỗ trợ**. Diễn đàn Meta xác
      nhận `pinned=true` trên comment không ăn, `is_pinned` trên Page post trả
      `(#100) You do not have sufficient permissions` dù đủ quyền. Chỉ ghim được bằng tay.
      **Không** tự động hoá bằng Selenium — trái `.cursor/rules/02-security.mdc`
- [ ] **Song song hoá pipeline** — đã có ở mục NOW; rà soát này chỉ củng cố: tool kia cũng
      tuần tự nên không học được gì, phải tự làm

Không lấy từ repo đó: dịch/TTS trả phí (OpenAI, FPT.AI), `googletrans` bản rc, lồng tiếng
kiểu nối một MP3 rồi kéo giãn video, lưu token vào file chữ thường, commit `.env`.

## AUDIT follow-ups (2026-08-28)

- [ ] Fix `config.LOG_FILE` — `app.py` references undefined attribute
- [ ] Gemini: skip/retry on API error instead of hard job fail — skip polish done; retry chưa
- [ ] Resume pipeline from existing `transcript.json` after late-stage failure
- [ ] Feed progress UI when sequential pipeline runs (Demucs/Gemini) — live badge only

## NEXT (Phase 15)

- [x] Full technical audit — `CURRENT_STATE.md` + `SYSTEM_AUDIT.md` (2026-08-28)
- [ ] Feed progress UI khi pipeline tuần tự (Demucs lâu) — heartbeat 20s đã có, hết báo treo nhầm; còn thiếu % thực trong lúc Demucs chạy
- [x] Edge TTS "No audio was received" → 4 lần thử, bỏ prosody rồi đổi giọng; thêm timeout 25 s/lần vì `communicate.save()` từng treo 16 phút (2026-08-28)
- [x] Gemini skip on API error (soft-fail polish) — 2026-08-28
- [x] UI 3 cột + live/stale badge — 2026-08-28
- [ ] Sub-routes `#/pages/…` cho nhiều trang nội dung
- [ ] Gemini retry / rate-limit handling

## NEXT (optional)

- [ ] Optional: CUDA Whisper (speed) — cần cài CUDA/cuBLAS 12 runtime (`cublas64_12.dll`); probe hiện trả `False` → ASR chạy CPU. Sau khi cài, xoá `temp/cuda_probe.json` để probe lại
- [ ] Optional: fix Demucs/lameenc on Windows App Control
- [ ] Retry-with-duck button on Demucs error (UI shortcut — B9)

## LATER

- [ ] Optional offline fallback polish (Piper/Argos) — not a product goal
- [ ] Listen-compare Edge NamMinh vs Piper / Windows An (curiosity only)

## DONE

- [x] F5 / thư viện: nút **Theo dõi** + auto-reconnect poll job `running` (2026-08-27)
- [x] Douyin e2e #2 keep-music + review → `dy_7675829736165084468_vi.mp4` (2026-08-27)
- [x] **Phase 14** UI + output quality (2026-08-27): health, presets, review filter/timeline/seek, mobile tabs, glossary API, 9:16 subs, MT context, mix sliders, library filter, video preview fix
- [x] **14.1** Health bar, preset, stale library, CJK highlight, glossary user file (2026-08-27)
- [x] Live Douyin e2e + library cleanup + preview flicker fix (2026-08-27)
- [x] Phase 13 polish + Douyin Source (2026-08-27)
- [x] Phases 0–12, UI refresh, MT/TTS defaults (2026-08-26)

## BLOCKED

- [ ] Cloud API keys / **paid** APIs as MVP requirement for MT/TTS
- [ ] Clone/run **reference repo** as a whole / Gemini as required path
- [ ] Auto Facebook upload (out of scope — user posts manually)
