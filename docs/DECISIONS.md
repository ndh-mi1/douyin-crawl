# DECISIONS LOG

Format for new entries:

```text
## YYYY-MM-DD — Title
- Decision:
- Reason:
- Consequence:
```

---

## 2026-09-26 — Web showroom + App-only runtime + credit = phút

- **Decision:** Web (Vercel) chỉ giới thiệu / đăng nhập / nạp PayOS / tải App. Pipeline Douyin→MP4 chỉ chạy trên **Windows App** (`WEB_PIPELINE_ENABLED=0` trên Render). Billing: **1 credit = 1 phút** nguồn, `max(1, ceil(duration/60))`. Free đăng ký = **10 phút**. Gói: 50k→30 · 100k→70 · 200k→160 phút.
- **Reason:** Free Render không gánh Whisper; local đã chứng minh chạy được; trừ theo phút công bằng hơn trừ theo clip.
- **Consequence:** Cloud ingest/jobs trả 403; App gọi `/api/app/deduct-credit` với `duration_s`/`minutes`. Chạy migration SQL `scripts/supabase_migrate_minutes.sql` trên Supabase.

---

- **Decision:** On Render/cloud, materialize Douyin Netscape cookies from `DOUYIN_COOKIES_B64` or `DOUYIN_COOKIES_CONTENT` at webui startup into `temp/douyin_cookies.txt`. Smart acquire prefers **browser → yt-dlp**. Browser also intercepts CDN media URLs, not only `aweme/detail` JSON.
- **Reason:** Git deploy has no `temp/` cookies; yt-dlp Douyin extractor still 403s with cookies (needs `a_bogus`). Local residential + cookies works via Chromium; datacenter without cookies returns empty page → «Không tìm thấy luồng video».
- **Consequence:** Operator must set/refresh the Render secret when cookies expire. `.dockerignore` keeps `temp/` out of images. Never commit cookies.

---

## 2026-09-13 — Chuẩn Hóa & Đồng Bộ Hệ Thống Card UI (Loại Bỏ Lệch Tông Giấy Kem, Thêm Bento Tile)

- **Decision:**
  1. **Loại bỏ thẻ giấy kem (`.card-paper-spotlight` & `.double-bezel-paper`)**: Toàn bộ các card trên Landing page (4 Trụ Cột Kỹ Thuật, So Sánh Web vs Windows App, Bảng Giá 100k) được chuyển đồng bộ 100% sang nền tối sang trọng Dark Industrial Surface (`#131C18` / `#18362F` kết hợp hào quang Electric Lime `#C5F26E` và chữ Cream `#F2EFE6`).
  2. **Khai báo chuẩn token `card` trong Tailwind CSS**: Thêm `card: { DEFAULT: "#131C18", deep: "#0F1613", hover: "#18241F", border: "rgba(255, 255, 255, 0.08)" }` vào `tailwind.config.ts`, khắc phục lỗi `bg-card` bị rỗng trên các trang điều khoản, bảo mật, hoàn tiền.
  3. **Chuẩn hóa khối thông số kỹ thuật con (`.bento-tile`)**: Bổ sung class `.bento-tile` trong `globals.css` làm chuẩn mực chung cho các ô thông số bên trong card trên toàn bộ Landing page, Workspace Dịch lẻ, Quản lý kênh và Kho video.
  4. **Đồng bộ Step [03] SubtitleCoverSlider**: Đổi container từ `bg-evergreen-dark` sang `card-spotlight` đồng bộ 100% với các bước [01]-[09] trong form Dịch lẻ.
- **Reason:** Khắc phục triệt để hiện tượng lệch tông bàn cờ (checkerboard clash) khiến giao diện bị phân mảnh phong cách, đảm bảo visual focus duy nhất cho gói Featured 50k, và mang lại vẻ đẹp chuyên nghiệp, đồng nhất theo đúng chuẩn Industrial Editorial.
- **Consequence:** Không còn thẻ màu kem chói mắt trên nền tối; toàn bộ giao diện từ Landing page đến 3 phân hệ chính (`/dich-le`, `/kenh`, `/kho-video`) đạt sự hài hòa, liền mạch tuyệt đối.

---

## 2026-09-07 — Supabase Dual-Driver, Auth Sync Admin API và Tiêu chuẩn Form UX Đăng ký / Đăng nhập

- **Decision:**
  1. **Dual-Driver Storage Architecture:** Sử dụng REST client thuần qua `urllib.request` trong `core/account_supabase.py` (zero external dependencies, bảo toàn dung lượng nhẹ cho app desktop). Tách biệt `auth.users` (quản lý danh tính đăng nhập trên GoTrue) và `public.accounts` (quản lý ví credit, lượt free, lịch sử job và hàm thủ tục ACID `consume_credit_atomic`). Tự động fallback 100% sang file JSON local khi offline hoặc không có biến môi trường Supabase.
  2. **GoTrue Admin Sync:** Gọi endpoint `POST /auth/v1/admin/users` với quyền `service_role` và cờ `email_confirm: true` khi tạo tài khoản, giúp người dùng đăng ký là dùng được ngay mà không bị gián đoạn bởi luồng gửi email xác nhận.
  3. **Tiêu chuẩn Form UX Đăng ký / Đăng nhập (`frontend/src/components/AuthModal.tsx`):**
     - Email: kiểm tra regex sau khi blur (`onBlur`), không báo đỏ khi đang gõ ký tự đầu tiên. Khi gặp lỗi email đã tồn tại, hiển thị kèm nút chuyển thẳng sang tab Đăng nhập và điền sẵn email.
     - Mật khẩu: bổ sung nút bật/tắt ẩn hiện `Eye`/`EyeOff`. Hiển thị checklist điều kiện thời gian thực (tối thiểu 6 ký tự, có số).
     - Xác nhận mật khẩu: trường nhập và kiểm tra trùng khớp thời gian thực.
     - Ràng buộc pháp lý: checkbox cam kết với link mở trực tiếp Điều khoản dịch vụ (`/terms`) và Chính sách bảo mật (`/privacy`).
     - Chống spam: disable nút gửi và xoay vòng loading spinner trong lúc đang gọi API.
- **Reason:** Tuân thủ mô hình Public Profiles chuẩn của Supabase, bảo đảm tính độc lập của bản cài đặt Windows Desktop offline, và nâng cao trải nghiệm người dùng đăng ký dịch vụ theo chuẩn SaaS hiện đại.
- **Consequence:** Khách hàng đăng ký trên web có thể nhìn thấy ngay tài khoản trong tab Authentication của Supabase, quản lý credit an toàn chống race condition, và thao tác mượt mà không gặp rào cản form.

---

## 2026-09-05 — Chuyển đổi 100% Next.js, bảo mật app đóng gói và hệ thống ánh sáng Luminous Glow

- **Decision:**
  1. **Chuyển đổi hoàn toàn sang Next.js:** Xóa bỏ hoàn toàn file `webui_static/index.html` và cơ chế fallback trong `webui.py`. Backend FastAPI chỉ phục vụ các trang được export tĩnh từ `frontend/out/` (`/`, `/dich-le`, `/kenh`).
  2. **Bảo mật mã nguồn App:** Script `scripts/package_windows_app.py` tự động biên dịch tất cả file `.py` (`webui.py`, `app.py`, `config.py`, và toàn bộ `core/`) sang bytecode `.pyc` trước khi đóng gói; loại bỏ thư mục công cụ phát triển `scripts/` khỏi zip phát hành.
  3. **Hệ thống ánh sáng Luminous Glow:** Bổ sung hiệu ứng hào quang neon Electric Lime (`.glow-lime`, `.glow-lime-hover`), nút tối sang trọng (`.glow-dark-btn`), card có đèn rọi xuyên tâm (`.card-spotlight`, `.card-featured-glow`), và các dải sáng ambient mờ lớn (`blur-[150px]`) để giao diện nổi khối xúc giác cao cấp, không bị tối trơ trọi.
- **Reason:** Đảm bảo trải nghiệm giao diện người dùng hiện đại, đồng bộ theo ngôn ngữ Industrial Editorial, tránh rò rỉ mã nguồn và công cụ benchmark nội bộ cho khách hàng cuối, đồng thời tối ưu hiệu suất tải trang bằng bản build tĩnh đã tối ưu của Next.js.
- **Consequence:** Không còn nợ kỹ thuật duy trì song song 2 bản HTML và TSX. Mọi thay đổi UI trong tương lai chỉ cần thực hiện trong `frontend/src/` và chạy `npm run build`.

---

## 2026-09-05 — Kiến trúc Hybrid (Web MVP + Windows App) và tích hợp PayOS Credit

- **Decision:** Tách sản phẩm thành 2 nhánh cùng dùng chung tài khoản & PayOS:
  - **Đường A (Web):** Hàng đợi tuần tự 1 worker trên server, giới hạn thời lượng <180s, dải che kéo thả 0–1, 1 clip miễn phí, TTL 24h xóa file, disclaimer bắt buộc.
  - **Đường B (Windows App):** Chạy local trên PC khách (không xếp hàng), khách tự cấu hình Gemini key và cookies Douyin trên máy họ (không gửi về server), trừ credit qua API có bảo đảm idempotent theo `job_id`.
  - **Tài khoản & Credit:** Tách biệt `free_remaining` (lượt dùng thử) và `credits` (nạp qua PayOS). Gói PayOS 50k (20 clip) và 100k (50 clip). Webhook có xác thực chữ ký HMAC-SHA256 (`PAYOS_CHECKSUM_KEY`).
  - **LLM Cascade:** Gemini 3.6 Flash → Flash-Lite → Groq/OpenRouter :free → MT.
- **Reason:** Tối ưu bài toán chi phí hạ tầng và độ trễ. Khách muốn nhanh có thể tải App chạy máy họ mà không nghẽn server; khách ngại cài đặt có thể dùng Web với hàng đợi 1 worker.
- **Consequence:** Cần thêm các endpoint quản lý tài khoản (`/api/account/*`), thanh toán PayOS (`/api/payment/*`), license client App (`/api/app/*`), và hàng đợi Web.

---

## 2026-08-31 — Chuẩn bị đăng Reels là một khâu riêng sau render (`core/thumbnail.py` + `core/splitter.py`)

- **Decision:** Thêm khâu `publish` chạy **sau** `render`, gồm hai module phẳng trong `core/`: `thumbnail.py` (ảnh bìa) và `splitter.py` (băm đoạn 9:16). `pipeline._publish_prep` gọi cả hai, ghi kết quả vào `output/reels/<tên file>/` (`cover.jpg`, `part01.mp4`, `part02.mp4`…) và **không bao giờ** làm hỏng job: mọi lỗi chỉ ghi vào artifact `cover_error` / `split_error`. Bật/tắt bằng `THUMBNAIL_ENABLED` và `SPLIT_ENABLED`, **cả hai mặc định bật**.
- **Reason:** Ranh giới trong `.cursor/rules/01-architecture.mdc` nói renderer chỉ lo mux/burn-in, nên nhồi vào `renderer.py` là sai chỗ. Đặt sau render vì cả hai khâu tiêu thụ **thành phẩm** (ảnh bìa phải là khung đã có phụ đề và tag; đoạn cắt phải là file người dùng sẽ đăng). Mặc định bật vì Reels chỉ nhận 3–90 giây, tức clip dài **hiện không đăng được**; nhưng khâu băm **không đụng** clip đã dưới 90 giây và đã đúng 9:16, nên clip ngắn không hề bị encode lại. Ảnh bìa chỉ tốn một file JPEG và vài lần trích khung, không encode video.
- **Consequence:** `output/` giữ nguyên các MP4 cũ; mọi file mới nằm dưới `output/reels/`. Web UI thêm nút «Tải ảnh bìa» và «Đoạn 1/2…» trong danh sách video của kênh, cùng hai endpoint `/api/jobs/{id}/cover` và `/api/jobs/{id}/parts/{n}`. Clip 400 giây sẽ sinh 5–6 đoạn, tức nhiều file hơn trước; muốn tắt thì đặt `SPLIT_ENABLED=0`.

## 2026-08-31 — Cắt theo mốc cue của phụ đề đã burn, không cắt mù; chỉ encode lại khi bắt buộc

- **Decision:** `plan_split_points` chia clip thành các đoạn **đều nhau** (`n = ceil(thời lượng / SPLIT_TARGET_SECS=85`, trần cứng `SPLIT_MAX_SECS=90`), rồi kéo từng mốc cắt về điểm an toàn gần nhất theo thứ tự ưu tiên: giữa khoảng lặng hai cue → đúng mép một cue → (chỉ khi cả cửa sổ ±20 giây không có lấy một chỗ ngắt) cắt mù kèm cảnh báo log. Mốc cue lấy từ **danh sách cue đã dùng để dựng `subs.ass`** (lịch dub), không phải `transcript.json`. Về encode: đoạn nào bắt đầu **đúng một keyframe** thì `-c copy`, còn lại encode lại bằng encoder mà `core/encoder_probe.py` đã chọn.
- **Reason:** Đo thật trên `output/7678922955501407488_vi.mp4`: keyframe cách nhau **8,53 giây** (256 khung). `-c copy` chỉ cắt được tại keyframe, nên nếu dùng copy cho mọi đoạn thì mốc cắt sẽ lệch tới 8,5 giây so với chỗ đã chọn — vừa rơi vào giữa câu vừa có thể vượt trần 90 giây. Chia đều thay vì "85 giây rồi phần thừa" vì lần chạy thật đầu tiên cho ra đoạn 89,4 giây kèm đuôi 4,7 giây, gần như không đăng được. Dùng lịch dub vì khi lồng tiếng, `subtitle_segments` (theo giọng đọc Việt) **khác** `transcript.json` (theo thoại Trung gốc); kiểm chứng cho thấy mốc lấy từ `transcript.json` rơi vào giữa một cue của `subs.ass`.
- **Consequence:** Đoạn đầu thường được copy nguyên (bắt đầu ở 0 giây, luôn là keyframe) nên không mất chất lượng; các đoạn sau encode lại một lần. `SPLIT_ASPECT_MODE` mặc định **`pad`** chứ không `crop`: clip ngang bị crop về 9:16 sẽ mất phần lớn khung hình **và ăn vào phụ đề Việt đã burn ở đáy**; phần viền là bản phóng to làm mờ của chính khung hình nên đỡ xấu hơn viền đen. Clip của kênh hiện tại đều đã 720×1280 nên nhánh này chưa chạy trong thực tế.

## 2026-08-31 — Ảnh bìa dùng Pillow (đã có sẵn), tiêu đề dịch từ tiêu đề Douyin

- **Decision:** Vẽ bìa bằng **Pillow**, không dùng FFmpeg `drawtext`. Font chọn theo danh sách `THUMBNAIL_FONT_CANDIDATES` (Segoe UI Bold trước) và **phải qua kiểm tra thật**: `font_renders_vietnamese` so bitmap của `ế ữ ạ Đ` với bitmap của một codepoint không tồn tại; giống nhau nghĩa là ô vuông và font bị loại. Khung nền chọn bằng cách trích 6 khung rải theo thời lượng (bỏ 8% đầu/cuối) rồi chấm điểm bằng **độ lệch chuẩn độ sáng** cộng một phần độ sáng trung bình. Tiêu đề lấy từ **tiêu đề Douyin đã bỏ hashtag rồi dịch qua MT sẵn có**; hỏng hoặc rỗng thì lùi về câu phụ đề Việt đầu tiên.
- **Reason:** `drawtext` không cho đo bề rộng chữ nên không thể tự xuống dòng theo bề rộng thật, và escape chuỗi tiếng Việt có dấu trong filter FFmpeg rất dễ hỏng. Pillow **đã nằm trong môi trường** (đi kèm Demucs/torchvision) nên đây không phải phụ thuộc mới — vẫn ghi vào `requirements.txt` vì nay có code phụ thuộc trực tiếp. Tiêu đề Douyin là câu "mồi" người sáng tạo gốc viết, hữu ích hơn câu thoại đầu tiên; hashtag thì phải bỏ vì dịch ra thành rác ("# Khoa học đại chúng # Kế hoạch chọ") — đây là lỗi phát hiện khi chạy thật.
- **Consequence:** Bìa 1080×1920 giữ đúng tỉ lệ clip. Dải chữ ở đáy được làm mờ mạnh (bán kính ≈ w/26) và phủ đen 90% theo một dốc bão hoà nhanh — hai mức nhẹ hơn thử trước đó vẫn để **phụ đề Việt đã burn của chính clip hiện mờ mờ sau tiêu đề**. Tag kênh đặt **ngay trên tiêu đề** chứ không ở mép trên, vì mép trên đã có watermark burn sẵn và hai chữ chồng lên nhau trông cẩu thả (nhìn thấy khi tự xem ảnh). Nếu máy không có font nào dựng được dấu tiếng Việt thì khâu bìa báo lỗi rõ ràng thay vì xuất ảnh đầy ô vuông.

## 2026-08-30 — Encoder render chọn bằng thăm dò thật; máy này dùng `h264_qsv`, không phải NVENC

- **Decision:** Thêm `core/encoder_probe.py` và `OUTPUT_VIDEO_ENCODER=auto`. Chế độ `auto` thử lần lượt `h264_nvenc` → `h264_qsv` → `h264_amf` bằng một lần **encode thật** (`testsrc2`, 0,4 giây), chỉ nhận encoder nào sinh ra file khác rỗng, rồi lưu kết quả vào `temp/encoder_probe.json`; không encoder nào chạy được thì quay về `libx264`. Tham số chất lượng tách theo encoder: `libx264` giữ `-crf 20`, `h264_qsv` dùng `-global_quality 18 -preset slow`, `h264_nvenc` dùng `-rc vbr -cq 20 -b:v 0 -preset p6 -tune hq`.
- **Reason:** Có tên trong `ffmpeg -encoders` không có nghĩa là chạy được. Máy này có **NVIDIA RTX 2050** nhưng `h264_nvenc` **hỏng**: bản FFmpeg 9.0 yêu cầu nvenc API 13.1 (driver 610 trở lên) trong khi driver đang cài là 576.52 chỉ cấp API 13.0, nên FFmpeg trả `Driver does not support the required nvenc API version`. Nếu chỉ đọc danh sách tên thì mỗi job sẽ chết ở phút thứ ba của khâu render. GPU tích hợp Intel UHD chạy `h264_qsv` bình thường. Mức `global_quality 18` chọn theo số đo SSIM trên đoạn 10 giây so với bản gần như không nén của **cùng** chuỗi filter: `libx264 -crf 20` đạt SSIM Y 0,9904; QSV ở 20 chỉ đạt 0,9889 (kém hơn); QSV ở 18 đạt 0,9909 (nhỉnh hơn). Quy tắc dự án là chất lượng thắng dung lượng.
- **Consequence:** Render clip 71 giây giảm từ 90 giây xuống 60 giây trong pipeline thật (đo riêng khâu encode video: 65,4 giây xuống 31,4 giây). File nặng thêm khoảng 25% (19,2 MB lên 23,9 MB) — chấp nhận được để đăng Reels. Khi nào người dùng nâng driver NVIDIA lên 610 trở lên thì xoá `temp/encoder_probe.json`, lần chạy sau sẽ tự nhận NVENC. `OUTPUT_VIDEO_CODEC` cũ vẫn được tôn trọng nếu đặt khác `libx264`, nên không phá cấu hình sẵn có.

## 2026-08-30 — Edge TTS gọi 4 câu một lúc; feed chạy 2 clip một lúc

- **Decision:** `TTS_EDGE_CONCURRENCY=4` — `_synthesize_edge_batch` dùng `asyncio.Semaphore` thay cho vòng lặp tuần tự, mỗi câu vẫn ghi ra file riêng nên thứ tự và mốc thời gian do danh sách `items` quyết định chứ không do thứ tự trả về. `FEED_CONCURRENCY=2` — `run_channel_feed` sản xuất hai clip cùng lúc bằng `ThreadPoolExecutor`, kết quả trả về đúng thứ tự catalog; `_feed_lock` vẫn chặn chạy trùng toàn cục; `_record_channel_result` bọc trong `_state_lock` vì đó là read-modify-write trên cùng một file JSON.
- **Reason:** Số đo ngày 2026-08-30. Edge TTS 10 câu: tuần tự 33,6 giây; song song 2 còn 5,5 giây; song song 4 còn 2,9 giây; song song 6 còn 2,2 giây. Mức 4 lấy gần hết phần lợi mà vẫn giữ nhịp gọi nhẹ cho một dịch vụ miễn phí. Chạy nhiều clip: một clip chạy riêng mất 247,8 giây, hai clip song song mất 380,4 giây trong khi làm lần lượt sẽ mất khoảng 495,6 giây, tức nhanh hơn 1,3 lần về sản lượng dù mỗi clip chậm đi khoảng 45%.
- **Consequence:** Khâu TTS của clip 71 giây giảm từ 129 giây xuống 32 giây. Mức song song clip đặt 2 chứ không cao hơn vì ASR đã ăn hết nhân CPU và mỗi clip nạp một model Whisper `medium` riêng, máy chỉ có 16 GB RAM. Nếu Edge bắt đầu trả lỗi nhiều thì hạ `TTS_EDGE_CONCURRENCY`; nếu máy hết RAM thì đặt `FEED_CONCURRENCY=1`, cả hai đều là biến môi trường.

## 2026-08-29 — Liệt kê video của kênh bằng trình duyệt thật (Playwright), không phải yt-dlp

- **Decision:** `discovery.list_account_videos` gọi `strategies/browser.py`: Chromium (Playwright) mở trang kênh với **profile bền** (`temp/douyin_browser`) + cookies người dùng đã export, để **chính trang web** gọi API `aweme/post` của Douyin, rồi đọc JSON đó từ event `response`. yt-dlp hạ xuống làm dự phòng. Bật/tắt bằng `DOUYIN_LIST_STRATEGY` (`browser` mặc định | `ytdlp`).
- **Reason:** yt-dlp 2026.08.19 **không còn extractor cho trang user Douyin** — mọi link `/user/<sec_uid>` đều trả `ERROR: Unsupported URL` rồi rơi về generic extractor. Gọi HTTP thuần (kể cả đủ cookies + header giống trình duyệt) chỉ nhận lại trang `验证码中间页`, vì Douyin ký request danh sách bằng `a_bogus` sinh trong JavaScript của trang. Chỉ trình duyệt thật mới tạo được chữ ký đó.
- **Consequence:** Thêm phụ thuộc `playwright` + ~200 MB Chromium (`python -m playwright install chromium`). Đo thực tế trên kênh của người dùng: lần đầu cần cửa sổ hiện để tự xác minh (~2 phút), các lần sau chạy ngầm ~15 giây cho 39 video nhờ profile giữ session. Nếu Playwright chưa cài, thông báo lỗi chỉ đúng lệnh cần chạy. **Không dùng dịch vụ giải captcha** — gặp captcha thì mở cửa sổ để người dùng tự xác minh (`DOUYIN_BROWSER_LOGIN_WAIT_S`, mặc định 240 s).

## 2026-08-29 — Mỗi kênh giữ cấu hình riêng; UI xoay quanh kênh

- **Decision:** `ChannelConfig{url, name, daily_limit, audio_mode, quality_preset, gemini_polish, pause_for_review, enabled}`; `FeedConfig.channels` là danh sách các object đó. Định danh kênh = `channel_id_for(url)` (slug + 6 ký tự sha1), dùng cho route `#/kenh/<id>`, API `/api/channels/<id>`, và artifact `feed_channel_id` của job. Landing page là menu thẻ kênh; mỗi kênh có trang riêng; `#/dich-le` giữ đường dịch một link lẻ.
- **Reason:** Người dùng muốn mở app ra là thấy danh sách kênh của mình, bấm vào kênh nào thì có video và công cụ của kênh đó để lấy file đăng Reels. Một bộ tuỳ chọn dùng chung không cho phép kênh A chạy Xịn lồng tiếng còn kênh B chạy Nhanh chỉ phụ đề.
- **Consequence:** `FeedConfig.from_dict` đọc file cũ và biến tuỳ chọn toàn cục thành mặc định cho từng kênh, nên nâng cấp không đổi cách kênh đang chạy; `channel_urls`/`channel_url` còn lại dưới dạng property. Job tạo **trước** thay đổi này thiếu `feed_channel_id` nên không hiện trong trang kênh (vẫn còn trong `/api/library` không lọc và trong `output/`).

## 2026-08-28 — Feed nhiều kênh (mặc định tối đa 5), mỗi kênh một con trỏ

- **Decision:** `FeedConfig.channel_urls` thay cho `channel_url`; `FeedState.channels` là map `url → {catalog, cursor, last_error}`. `FEED_MAX_CHANNELS=5`, `FEED_DAILY_LIMIT=3` **mỗi kênh mỗi ngày**. Feed chạy tuần tự từng kênh, lỗi một kênh không chặn kênh còn lại. Feed dùng preset **Xịn** (`model=medium`, beam 5, Gemini, Edge rate của Xịn) qua tham số `artifacts` mới của `run_pipeline`, để output feed giống hệt chạy tay.
- **Reason:** Người dùng muốn thử 5 kênh trước, mở rộng sau, và xác nhận "bản Xịn vẫn ok nhất". Con trỏ dùng chung sẽ khiến kênh này nhảy cóc video của kênh kia.
- **Consequence:** File `feed_state.json` cũ (catalog/cursor phẳng) **không được migrate** — cố ý. Cursor chỉ là tối ưu quét; `was_ingested` mới là thứ chặn tải trùng, nên mất cursor chỉ tốn một lần quét lại. `FeedConfig.channel_url` giữ lại dưới dạng property (kênh đầu) để đọc file cấu hình cũ. 5 kênh × 3 clip ≈ 2,5 giờ máy/ngày theo số đo hiện tại.

## 2026-08-28 — Không nhồi ngữ cảnh câu trước vào MT thuần

- **Decision:** Bỏ `with_prev_context` trong `core/translator.py`. Mỗi cue gửi đi một mình.
- **Reason:** Google/MyMemory là máy dịch, không phải LLM — chúng dịch **mọi thứ** nhận được, kể cả dòng ngữ cảnh `上文：…`. Kết quả trả về là "Ảnh trên: <câu trước> (<câu trước nữa>)", nên mỗi phụ đề hiển thị nội dung của câu liền trước và lệch nguyên một nhịp. Người dùng thấy ở bản preset Nhanh: "sub như cứt, bị lặp lại". Preset Xịn trông ổn chỉ vì Gemini viết lại toàn bộ và che mất lỗi.
- **Consequence:** Chất lượng MT thô tăng rõ; quan trọng hơn là output không còn phụ thuộc Gemini để đọc được — cần thiết khi chạy nhiều clip/ngày và có thể chạm trần free tier. Muốn dịch có ngữ cảnh thật thì phải làm ở tầng LLM (Gemini), không phải ở tầng MT.

## 2026-08-28 — Dub-over-original becomes the default; Demucs keep-music is opt-in

- **Decision:** Default dub mode is **`duck`** (Vietnamese TTS over the original audio held at `DUB_ORIGINAL_VOLUME=0.22`, sidechain-ducked while speech plays). Demucs keep-music moves to an advanced option. All presets (Nhanh/Chuẩn/Xịn) use `duck`; `_parse_audio_mode` and the API default to `duck`; UI `LS_PRESET` bumped to `v4`.
- **Reason:** User verdict "tiếng rè rè nghe kinh". Root cause: Demucs was fed `audio.wav`, the **16 kHz mono ASR track**, while the source was 44.1 kHz stereo — the bed lost everything above 8 kHz. Even with that fixed, separation costs ~20 min per 7-min clip on CPU. User: "không cần lọc hoàn toàn tiếng cũ nữa, chỉ cần lồng tiếng, nhưng phải chuẩn."
- **Consequence:** ~20 min saved per clip and no separation artifacts. `keep_music` now separates `audio_hq.wav` (44.1 kHz stereo, `MUSIC_SEPARATION_*`) when chosen, but that path is **not listen-verified**. Bed/dub balance chosen by A/B/C listening test: bed 0.22, dub 1.12.

## 2026-08-28 — CUDA must pass a real decode probe before ASR uses it

- **Decision:** `auto` device picks GPU only after `core/cuda_probe.py` runs a throwaway `tiny` decode on CUDA in a child process (90 s timeout) and caches the verdict per ctranslate2 version in `temp/cuda_probe.json`.
- **Reason:** `ctranslate2.get_cuda_device_count()` reported a device, the model loaded on CUDA, then the decode hung with 0% CPU for 17 minutes. Real cause: missing `cublas64_12.dll`.
- **Consequence:** A broken CUDA install costs one 90 s probe instead of a dead job. Delete `temp/cuda_probe.json` after installing the CUDA/cuBLAS 12 runtime to re-probe.

## 2026-08-27 — Audio mix polish (sidechain duck + AAC)

- **Decision:** Shared `core/audio_mix.build_dub_mix_filter`: high-pass bed, compress TTS, **sidechain duck** music under speech, loudnorm **-16 LUFS**, AAC **192k / 48 kHz** on render.
- **Reason:** Flat `amix` let BGM cover Vietnamese dialogue; low AAC bitrate dulled output.
- **Consequence:** `mixer.py` + `renderer` duck path use same graph; tune via `MUSIC_BED_VOLUME`, `MIX_SIDECHAIN_DUCK`, `OUTPUT_AUDIO_BITRATE`.

## 2026-09-11 — Tool Dịch Lẻ (Single-Video Pipeline) là Chuẩn Mực Cốt Lõi (Golden Baseline)

- **Decision:** Đóng gói hoàn thiện công cụ Dịch Lẻ (`/dich-le`) thành bản phát hành tiêu chuẩn (`Douyin-Vi-App-Windows.zip`) kèm FFmpeg và tự động kiểm tra thư viện; đồng thời xác lập toàn bộ quy trình pipeline của Dịch Lẻ là **Golden Baseline (chuẩn mực cốt lõi)** của toàn bộ dự án.
- **Reason:** Pipeline dịch lẻ đã được kiểm chứng thực tế 100% hoàn chỉnh: bóc tách Faster-Whisper, cascade polish Gemini Flash / Lite / MT, giọng đọc tự nhiên Edge TTS NamMinh, Ducking nhạc nền 22%, huy hiệu kênh tự động ở mép trên, và phụ đề tiếng Việt tự động căn chính giữa dải mờ che sub Trung (`cover_top`..`cover_bottom`). Mọi tính năng khác (quét kênh tự động, xử lý theo lô, auto-Reels, nạp credit PayOS) đều mở rộng và kế thừa trực tiếp từ pipeline này, tuyệt đối không tạo nhánh logic xử lý video riêng biệt.
- **Consequence:** 
  - `dist/Douyin-Vi-App-Windows.zip` được build tự động kèm `Chay-App.bat` thông minh (tự nạp `bin/ffmpeg.exe`, tự kiểm tra & cài đặt `requirements.txt` khi thiếu).
  - Mọi module mở rộng (`core/channel_feed.py`, batch runners, schedulers) chỉ đóng vai trò phân phối việc (job dispatcher) vào `core/pipeline.py` mà không tự can thiệp render.

## 2026-08-27 — Phase 15: channel feed + Gemini polish + multi-page UI

- **Decision:** User configures one Douyin **channel URL**; daily job ingests up to **4** videos **bottom-up**, pipeline **sequentially** (MT → optional **Gemini** → TTS/render). Web UI: `#/pc-setup/daily` (feed) + `#/pc-setup/videos` (dịch + thư viện + player). Gemini via `GEMINI_API_KEY` env.
- **Reason:** Product direction: automated channel workflow + higher-quality VI dialogue via Gemini rewrite before dubbing; separate pages for future content sites.
- **Consequence:** `core/channel_feed.py`, `core/translator_gemini.py`, feed APIs + scheduler; `temp/feed_config.json` / `feed_state.json`; document key in SECURITY.md.

## 2026-08-27 — Phase 14: vertical subtitle layout + MT context cue

- **Decision:** ASS subtitles use `resolve_subtitle_style_for_video()` (PlayRes + margin/font/chars for 9:16); default font **Segoe UI**; MT adds **one previous-cue context** only for `OnlineTranslator` / `CascadeTranslator` (not offline Argos/Fake); preset **Xịn** sets `TTS_EDGE_RATE_QUALITY=-5%`; mix volumes stored per-job in `status.artifacts`.
- **Reason:** Douyin vertical clips need readable VI subs without edge overflow; online MT benefits from short context without breaking offline tests/backends; slower Edge rate improves clarity on preset Xịn.
- **Consequence:** `webui` glossary API + review UX (filter, source seek); optional user glossary in `temp/glossary_user.json`; library **Theo dõi** + auto-poll sau F5 khi job `running`.

## 2026-08-25 — Local-first architecture

- **Decision:** Process media on the local machine; MVP must not require paid cloud APIs after models/deps are installed.
- **Reason:** Cost control, privacy, Windows desktop use case.
- **Consequence:** Prefer faster-whisper, local MT (e.g. Argos), local TTS; document any network exception in `SECURITY.md`.

## 2026-08-25 — Windows primary environment

- **Decision:** Windows is the primary OS target.
- **Reason:** User environment and FFmpeg/PATH workflows on Win32.
- **Consequence:** Test path separators, console encoding, FFmpeg filter paths; avoid Unix-only assumptions.

## 2026-08-25 — Python 3.11+

- **Decision:** Implement in Python 3.11+.
- **Reason:** Typing ergonomics and ecosystem for Whisper/FFmpeg wrappers.
- **Consequence:** Use modern type hints; note that developer machine may run newer Python — keep compatibility ≥3.11.

## 2026-08-25 — FFmpeg for media

- **Decision:** Use system FFmpeg via subprocess argument lists for extract/mix/render.
- **Reason:** Reliable codec support without reimplementing media IO.
- **Consequence:** FFmpeg must be on PATH; audit subprocess usage; never `shell=True` without explicit justification.

## 2026-08-25 — faster-whisper for ASR

- **Decision:** Use faster-whisper for Chinese ASR with CPU fallback.
- **Reason:** Local STT with timestamps.
- **Consequence:** First-run model download possible; configure `WHISPER_*` via env/`config.py`.

## 2026-08-25 — Local translation preferred

- **Decision:** Prefer offline translation (Argos or equivalent) zh→vi, segment-by-segment.
- **Reason:** Zero marginal cost; no silent online API.
- **Consequence:** Missing language packs must raise clear setup errors.

## 2026-08-25 — No DB / Docker / Redis / Celery for MVP

- **Decision:** Filesystem job dirs + JSON metadata only.
- **Reason:** Smallest working local tool.
- **Consequence:** No distributed queue; batch (Phase 12) stays process-local.

## 2026-08-25 — Modular pipeline; downloader decoupled

- **Decision:** `VideoSource` abstraction; pipeline consumes local paths only.
- **Reason:** Swap input providers later without rewriting ASR→render.
- **Consequence:** URL / Douyin sources stay outside pipeline internals; pipeline consumes local paths only.

## 2026-08-25 — Reference repos are for learning, not blind copying

- **Decision:** External repositories may be studied for architecture/algorithms only.
- **Reason:** Security and maintainability; avoid unknown malware/backdoors.
- **Consequence:** Independent implementation unless a dependency is explicitly reviewed and intentionally adopted. Static-analysis-first; never auto-install/execute reference repos.

## 2026-08-25 — Caoboi1/douyin-vi-pipeline: static study only

- **Decision:** Treat https://github.com/Caoboi1/douyin-vi-pipeline as **read-only remote reference**. No clone-to-run. Adopt only independently rewritten ideas from files rated safe in `docs/REFERENCE_AUDIT.md`.
- **Reason:** User requires absolute safety posture; reference is not 100% trusted; it uses Gemini + edge-tts + yt-dlp (conflicts with local-first MVP and our access-control policy).
- **Consequence:** Agents must not install/run that repo. Prefer local ASR/MT/TTS. See `REFERENCE_AUDIT.md` for per-file allow/deny.

## 2026-08-25 — MVP includes TTS + dubbing (roadmap)

- **Decision:** Roadmap includes Vietnamese TTS and audio mix phases before calling the product “complete.”
- **Reason:** Product goal is translation **and** dubbing, not subtitles-only.
- **Consequence:** Phases 6–7 are first-class; exact TTS engine TBD — record here when chosen.

## 2026-08-25 — Subtitles remain first-class even with dubbing

- **Decision:** Generate Vietnamese subtitles in addition to TTS/dub.
- **Reason:** Accessibility and sync verification.
- **Consequence:** Subtitle stage stays in critical path for MVP.

## 2026-08-26 — Local TTS via pyttsx3 / Windows SAPI

- **Decision:** Use **pyttsx3** (Windows SAPI5) for Vietnamese TTS in MVP. Do **not** require edge-tts or cloud TTS.
- **Reason:** Offline after OS voices are installed; zero API cost; fits local-first / SECURITY posture.
- **Consequence:** Voice quality depends on installed SAPI voices (prefer a Vietnamese voice id via `TTS_VOICE_ID`). Missing engine → clear `TTSError`. Network TTS remains blocked for MVP core.

## 2026-08-26 — Windows TTS backend: System.Speech (default)

- **Decision:** On Windows, default TTS backend is **System.Speech** via one PowerShell batch (`TTS_BACKEND=auto`). Keep pyttsx3 as fallback (`TTS_BACKEND=pyttsx3`).
- **Reason:** Repeated pyttsx3/COM init hung / leaked memory on this host during multi-segment dub.
- **Consequence:** Still offline/local; still depends on installed OS voices (often English-only until a Vietnamese voice is installed).

## 2026-08-26 — Prefer eSpeak NG for Vietnamese when Windows voice missing

- **Decision:** `TTS_BACKEND=auto` prefers **eSpeak NG** (`-v vi`) when `espeak-ng` is installed; else System.Speech; else pyttsx3.
- **Reason:** This Windows Single Language SKU cannot reliably add Vietnamese SAPI voices (“Add voices” no-op / license one display language).
- **Consequence:** Offline Vietnamese dub works without Microsoft voice packs; quality is robotic but intelligible. Override with `TTS_BACKEND=system_speech` if a VI SAPI voice is later installed.

## 2026-08-26 — Windows VI language pack present; SAPI An still blocked

- **Decision:** Keep **Piper** as default VI TTS. Do not claim System.Speech An works until classic SAPI lists `vi-*`.
- **Reason:** User installed Windows Vietnamese (language pack + TTS). OneCore token `MSTTS_V110_viVN_An` exists, but `System.Speech` only sees EN Desktop voices unless An is copied into `HKLM\SOFTWARE\Microsoft\Speech\Voices\Tokens` (admin).
- **Consequence:** Document elevated registry copy as optional unlock; Piper remains the reliable offline path.

## 2026-08-26 — SAPI An unlocked via elevated OneCore copy

- **Decision:** After admin `Copy-Item` of `MSTTS_V110_viVN_An` into `HKLM\...\Speech\Voices\Tokens`, System.Speech lists **Microsoft An (vi-VN)**. Default backend remains **Piper** (`auto`); use `TTS_BACKEND=system_speech` to force An.
- **Reason:** User completed the elevated registry copy successfully (verified Speak → WAV).
- **Consequence:** Two local VI voices available; Piper still preferred for neural quality unless user opts into An.

## 2026-08-26 — Subtitles follow TTS timing when dubbing

- **Decision:** When `--dub` is on, ASS/SRT timings are taken from the **actual spoken VI clip timeline** (`DubTrackResult.timed_segments`), not the original Chinese ASR slots.
- **Reason:** Natural-pace TTS (and Edge NamMinh) often runs longer than ZH slots; keeping ASR times made subs and voice look uneven.
- **Consequence:** Subs stay locked to voice; may drift slightly vs original mouth movement. Subtitle-only (no dub) still uses ASR times.

## 2026-08-26 — Product policy: free + quality-first (offline optional)

- **Decision:** Default stack may use **free network** services. **Do not** require offline. **Do not** require paid APIs. Optimize for **subtitle/dub output quality**.
- **Reason:** User confirmed: “chỉ cần free, không cần offline… quan trọng là output phải thật xịn.”
- **Consequence:** Defaults stay Edge TTS NamMinh + MyMemory MT + Whisper medium + Demucs keep-music. Offline (Piper/Argos/SAPI) remain opt-in fallbacks. Agents must not re-impose “offline-only MVP” as a hard goal. Document new free network endpoints in `SECURITY.md`.

## 2026-08-27 — Demucs keep-music duck fallback

- **Decision:** If `separate_instrumental` (Demucs) fails during keep-music dub, pipeline **continues** with duck-original mix instead of failing the job.
- **Reason:** Windows App Control often blocks `lameenc` DLL; user still needs a finished MP4.
- **Consequence:** `status.artifacts.demucs_fallback=duck`; true keep-music requires fixing Demucs/policy on the machine.

## 2026-08-27 — Douyin cookies: file only for yt-dlp

- **Decision:** Prefer **cookies file** (`temp/douyin_cookies.txt` or `DOUYIN_COOKIES_FILE`). Do **not** default `DOUYIN_COOKIES_FROM_BROWSER` on Windows — Edge/Chrome DB lock + DPAPI break yt-dlp. User exports via browser extension on douyin.com.
- **Reason:** Platform requires cookies; live browser read unreliable on Chromium on Windows.
- **Consequence:** `export_douyin_cookies.ps1` + README; health API reports cookie path; `douyin_cookies.txt.txt` accepted as fallback name.

## 2026-08-27 — Phase 13 Douyin Source adopts yt-dlp

- **Decision:** First acquisition strategy is **`YtDlpStrategy`** (`yt-dlp` Python package / CLI). Douyin watch/channel URLs route through `core/douyin_source/` (not `DirectUrlSource`). Optional cookies via env `DOUYIN_COOKIES_FILE`. Dedupe ingested ids in `temp/douyin_state.json`. Default account limit = 4 (`DOUYIN_DEFAULT_LIMIT`).
- **Reason:** Mandatory Douyin ingestion; yt-dlp is the reviewed free strategy; pipeline stays strategy-agnostic (local paths only).
- **Consequence:** CLI accepts Douyin URLs; UI `POST /api/douyin/ingest` + library; fail with `DouyinSourceError` when platform/yt-dlp blocks. Live success depends on Douyin/network/cookies — not guaranteed.

## 2026-08-27 — Douyin ingestion is mandatory (policy reversal)

- **Decision:** Douyin channel/video **ingestion is a required product capability**. Older “no platform scrape / refuse Douyin hosts / yt-dlp Douyin blocked” project rules are **superseded**. Agents must not mark Douyin Source `BLOCKED` only because scraping is hard. Manual upload is **not** an accepted permanent replacement.
- **Reason:** Product owner elevated Douyin ingestion to a hard requirement (2026-08-27). Prior safety text was project-self-imposed and blocked delivery.
- **Consequence:** Implement modular `DouyinSource` (discovery → metadata → media → validate → local path). Prefer pluggable strategies (starting candidate: **yt-dlp** as reviewed dependency). Keep forbidding credential harvesting and commercial CAPTCHA SaaS. Document ToS / rate-limit / anti-bot **risks** honestly; fail clearly when the platform blocks.

## 2026-08-27 — Phase 11 direct URL helper (still valid, not Douyin)

- **Decision:** Keep `DirectUrlSource` for generic HTTP(S) **direct media** links. It is a helper, **not** the Douyin product path. Host blocklists that refuse `douyin.com` must be removed or narrowed when Douyin Source lands (Douyin URLs route to `DouyinSource`, not `DirectUrlSource`).
- **Reason:** Direct CDN fetch remains useful; Douyin watch/channel URLs need a dedicated module.
- **Consequence:** `resolve_to_local_video` will dispatch Douyin hosts to Douyin Source once implemented.

## 2026-08-27 — Phase 12 sequential batch (filesystem summary)

- **Decision:** Batch is sequential `run_pipeline` over a file list / directory; write `temp/batches/<id>/summary.json`. No Redis/Celery/DB.
- **Reason:** Matches MVP “no distributed queue”; reuses existing job dirs.
- **Consequence:** CLI `--batch` / `--batch-dir`; continue-on-error by default (`--stop-on-error` optional).

## 2026-08-26 — UI review-gate + polish defaults

- **Decision:** Local web UI pauses after translation (`waiting_review`); user edits Vietnamese cues then `continue_pipeline`. Default MT is **`TRANSLATE_BACKEND=auto`** (Google → MyMemory → Argos). UI Whisper default **medium**; audio mode radio defaults to keep-music dub. Mix applies light **loudnorm** after amix; TTS may raise tempo toward **1.35** when backlog drifts.
- **Reason:** Human edit of free MT is the biggest quality lever; Google is often better when SSL works; UI must match quality defaults and show progress/preview.
- **Consequence:** CLI remains non-pausing by default (`pause_for_review=False`). Web UI always pauses for review. Document free-network MT/TTS clearly in UI copy.

## 2026-08-26 — Default MT: MyMemory (free network) + glossary tokens

- **Decision:** (Superseded default) Prefer online free MT via `deep-translator`. Current default is **`auto`** (see entry above); force MyMemory with `TRANSLATE_BACKEND=mymemory`. Glossary uses durable tokens `⟦Nn⟧` for Argos mask path. Per-cue translate (`TRANSLATE_CHUNK_CHARS=0`).
- **Reason:** Argos zh→vi was unusable for dialogue (wrong names, garbled lines). User already accepted free network for Edge TTS.
- **Consequence:** Translation needs network by default; offline via `TRANSLATE_BACKEND=argos`.

## 2026-08-26 — Default TTS: Edge NamMinhNeural (free network)

- **Decision:** Default `TTS_BACKEND=edge` with voice **`vi-VN-NamMinhNeural`** (male VI) via `edge-tts`. Offline backends remain: `piper`, `espeak`, `system_speech`, `pyttsx3`.
- **Reason:** User explicitly prefers this free Microsoft neural male voice over offline Piper/An; offline not required.
- **Consequence:** Dubbing needs network; document in `SECURITY.md`. Override with `TTS_BACKEND=piper` or `system_speech` for offline.

## 2026-08-26 — Prefer Piper neural TTS + clearer dub mix

- **Decision:** `TTS_BACKEND=auto` prefers **Piper** under `models/piper/` when present; then eSpeak; then System.Speech. Default `--dub` **replaces** original audio; use `--duck-original` for a ~4% bed (`DUB_ORIGINAL_VOLUME=0.04`, `DUB_TTS_VOLUME=1.15`).
- **Reason:** eSpeak sounded dull; previous 12% original bed covered Vietnamese speech.
- **Consequence:** One-time download of Piper ONNX from Hugging Face (documented); better local VI voice; clearer dialogue by default.

## 2026-08-26 — Subtitle quality: Whisper medium + chunk MT

- **Decision:** Default `WHISPER_MODEL=medium` with beam search + Mandarin prompt; translate short cues in chunks (`TRANSLATE_CHUNK_CHARS=48`); split long ASS cues so text is not truncated; optional glossary via `TRANSLATE_GLOSSARY_JSON` / defaults (陆总, 苏软软, …).
- **Reason:** User reported inaccurate subs — root cause was noisy ASR (`small`) and per-line Argos without context.
- **Consequence:** Better Chinese transcript + fuller on-screen VI text; Argos still limits name/prosody quality offline.

## 2026-08-26 — Piper medium + natural-pace dub timeline

- **Decision:** Prefer **`vi_VN-vais1000-medium`** (22.05 kHz) over `25hours_single-low`. Dub timeline keeps **natural speaking rate**, spills into gaps before the next cue, and caps `atempo` at **`TTS_MAX_TEMPO=1.2`** (overflow allowed rather than chipmunk/cut words). Music bed default **`MUSIC_BED_VOLUME=0.45`**.
- **Reason:** Hard slot-fitting at 1.75× made speech scratchy, clipped, and incomplete vs subtitles.
- **Consequence:** Sync may drift slightly on dense lines; intelligibility preferred over perfect mouth-lock.

## 2026-08-26 — Keep music bed via Demucs vocal separation

- **Decision:** Default `--dub` uses **Demucs** (`--two-stems=vocals`) to remove original speech, keep instrumental/SFX, then mix Vietnamese TTS on that bed.
- **Reason:** User wants “replace voice only, keep BGM” — ducking the full mix cannot remove Chinese speech cleanly.
- **Consequence:** First Demucs run downloads model weights; slower dub; flags `--replace-audio` / `--duck-original` remain for other policies.

## 2026-08-26 — Dub mix: duck original under TTS

- **Decision:** Default dub mode keeps a quiet original bed (`DUB_ORIGINAL_VOLUME`, default ~0.12) mixed under the TTS track (`DUB_TTS_VOLUME`). Optional replace-only via CLI flag.
- **Reason:** Retains ambience/music while speech is Vietnamese; matches product “dubbing” not mute-replace.
- **Consequence:** `render_subtitle(..., mix_with_original=True)` + FFmpeg `amix`; timeline built in `core/tts.py` / `core/mixer.py` with per-segment `adelay` and optional `atempo` fit.

## 2026-08-26 — Job dirs + status JSON (no DB)

- **Decision:** Each run uses `temp/jobs/<job_id>/` with `status.json` and intermediate artifacts; final MP4 stays under `output/` (or `--output`). Orchestration lives in `core/pipeline.py`.
- **Reason:** Filesystem-only jobs match MVP “no DB” rule and prepare Phase 12 batch.
- **Consequence:** CLI delegates to `run_pipeline`; UI/batch can reuse the same API.

## 2026-09-26 — Local web UI binds 127.0.0.1 only

- **Decision:** Phase 10 FastAPI UI (`webui.py`) listens only on localhost (`127.0.0.1` / `::1`); refuse other bind hosts.
- **Reason:** Avoid accidental LAN exposure of upload/job API on a desktop tool.
- **Consequence:** Open `http://127.0.0.1:8765`; document in `SECURITY.md` + README.

## 2026-09-19 — Browser acquisition strategy for Douyin video downloads (a_bogus bypass)

- **Decision:** Default Douyin acquisition strategy is **`SmartAcquisitionStrategy`** (`auto`), which prioritizes **`BrowserAcquisitionStrategy`** (Playwright Chromium) and gracefully falls back to `YtDlpStrategy`.
- **Reason:** Douyin web detail API (`/aweme/v1/web/aweme/detail/`) requires client-side WebAssembly `a_bogus` signatures. `yt-dlp` currently lacks `a_bogus` computation and fails with HTTP 403 / "Fresh cookies are needed". A real Chromium session executes Douyin's JavaScript natively, registers session tokens dynamically, and intercepts direct 1080p unwatermarked CDN MP4 streams without requiring users to export cookies manually.
- **Consequence:** Eliminates 403 Forbidden errors when users paste Douyin URLs on Web UI or CLI. Downloads pristine 1080p unwatermarked videos in ~15–20s. Public video loads do not inject stale cookies by default, preventing expired session lockouts. Override via `DOUYIN_ACQUIRE_STRATEGY=browser` or `ytdlp`.

