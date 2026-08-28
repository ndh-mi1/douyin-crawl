# PROGRESS LOG

Factual development journal. Do not invent completed application features.

Entry format:

```text
## YYYY-MM-DD
- Phase:
- What changed:
- Files changed:
- Tests run:
- Result:
- Known issues:
- Next step:
```

---

## 2026-08-29 (Số "còn chờ" không khớp thực tế; clip lỗi mất luôn)

- Phase: 15
- What changed: Kiểm tra theo yêu cầu user cho thấy hàng đợi sai. `pick_next_metas`
  đẩy `cursor` **ngay khi chọn**, nên clip nào lỗi coi như đã tiêu thụ và không bao
  giờ chạy lại; `remaining` cũng đếm theo cursor nên báo "còn 1" trong khi chỉ có 3/9
  clip ra MP4. Thay bằng bookkeeping thật: `ChannelProgress.completed` +
  `attempts`, clip lỗi được thử lại tới `FEED_MAX_ATTEMPTS` (2) rồi mới bỏ qua,
  `is_done` còn kiểm tra file `output/<id>_vi.mp4` nên state cũ vẫn khớp và xoá MP4
  thì clip quay lại hàng đợi. `acquire_video_meta` dùng `force=True` vì clip retry
  đã bị dedupe chặn.
- Files changed: `core/channel_feed.py`, `config.py`, `tests/test_channel_feed.py`,
  `docs/PROGRESS.md`, `docs/TODO.md`
- Tests run: `pytest tests -q` — 198 passed
- Result: Trước: Garage báo "còn chờ 1" nhưng thật ra 6/9 clip mất trắng. Sau:
  Garage còn chờ 7, đã xong 3; Thể dục còn chờ 52, đã xong 2; mỗi lần bấm chọn đúng
  3 clip chưa có MP4.
- Known issues: "1 lần bấm = 3 MP4" vẫn phụ thuộc job không lỗi; nay lỗi sẽ được thử
  lại lần chạy sau thay vì mất.
- Next step: Bấm «Chạy toàn bộ kênh» và đối chiếu số MP4 mới với số clip đã lấy.

## 2026-08-29 (Hai lỗi làm job kênh biến mất giữa chừng)

- Phase: 15
- What changed: Chạy thật kênh Garage lộ hai lỗi. (1) `core/pipeline.py` bắt
  `TranslationError` để bỏ qua Gemini khi API lỗi nhưng **không import** tên đó, nên
  Gemini hỏng → `NameError` → job chết ở 46%. (2) Clip không có tiếng nào khiến
  `transcribe_audio` raise "produced no speech segments", làm hỏng job thay vì xuất
  video gốc — nhánh music-only chỉ xử lý trường hợp có cue nhưng bị lọc hết.
  Thêm nút landing "Chạy toàn bộ kênh" (commit trước) và cho job bị gián đoạn được
  kiểm tra lại mỗi lần UI đọc, vì FFmpeg con vẫn ghi tiếp sau khi server restart.
- Files changed: `core/pipeline.py`, `core/transcriber.py`, `webui.py`,
  `webui_static/index.html`, `tests/test_pipeline.py`, `tests/test_transcriber.py`,
  `tests/test_webui.py`, `docs/PROGRESS.md`, `docs/TODO.md`
- Tests run: `pytest tests -q` — 195 passed (thêm test soft-fail Gemini, clip câm,
  và job gián đoạn tự chuyển done)
- Result: Nhánh soft-fail Gemini trước đây **chưa hề có test**, nên `NameError` lọt
  qua. Job `20260828_190051` (Garage, 7 ph 35) render xong 285 MB dù server restart.
- Known issues: Job `20260828_191345` và `20260828_192314` đã hỏng, cần chạy lại.
- Next step: Chạy lại toàn bộ kênh bằng nút mới sau khi restart Web UI.

## 2026-08-29 (Lồng tiếng tụt dần sau thoại gốc)

- Phase: 15
- What changed: Đo job `20260828_175121`: dub trôi từ +0.9 s tới **+4.8 s** qua chuỗi
  7 câu liền nhau, rồi reset về ~0 ở khoảng lặng. Gốc rễ: câu tiếng Việt cần ~2.5 s
  trong khe tiếng Trung ~1.2 s, mà trần tăng tốc quá thấp nên phần tràn dồn sang câu
  sau. Ba thay đổi: (1) Gemini polish nhận `giay` + `toi_da_ky_tu` mỗi cue
  (`budget_chars`, `TTS_VI_CHARS_PER_SEC=15`) và được yêu cầu rút gọn cho vừa;
  (2) `TTS_EDGE_RATE_QUALITY` `-5%` → `+0%` (preset Xịn đang cố tình đọc chậm);
  (3) `TTS_MAX_TEMPO_BACKLOG` 1.35 → 1.5 và boost theo backlog mạnh hơn
  (`min(0.3, backlog*0.2)` từ ngưỡng 0.2 s).
- Files changed: `core/translator_gemini.py`, `core/tts.py`, `config.py`, `AGENTS.md`,
  `tests/test_tts.py`, `tests/test_gemini_polish.py`, `docs/PROGRESS.md`, `docs/TODO.md`
- Tests run: `pytest tests -q` — 193 passed
- Result: Mô phỏng 7 cue liền nhau (mỗi cue 2 s, cần 2.5 s): độ trễ ổn định ở **+0.35 s**
  thay vì tích lũy. Chưa nghe kiểm chứng trên clip thật.
- Known issues: Chỉ preset Xịn có Gemini rút gọn; preset Nhanh/Chuẩn vẫn dựa vào tăng tốc.
- Next step: Chạy lại một clip nhiều thoại và nghe xem dub đã bám thoại gốc chưa.

## 2026-08-29 (Job kẹt "đang chạy 95%" sau khi restart Web UI)

- Phase: 15
- What changed: Khi Web UI bị tắt/khởi động lại giữa chừng, luồng xử lý chết theo
  nhưng `status.json` vẫn `running`, nên UI báo "treo" vĩnh viễn dù FFmpeg đã render
  xong file. Thêm hook startup `_recover_orphan_jobs`: job còn `running`/`pending`
  sẽ được kiểm tra bằng `_is_playable` (ffprobe qua `get_media_duration`) trên
  `output`/`planned_output` — đọc được thời lượng thì đánh dấu `done`, không thì
  `error` kèm hướng dẫn chạy lại.
- Files changed: `webui.py`, `tests/test_webui.py`, `docs/PROGRESS.md`, `docs/TODO.md`
- Tests run: `pytest tests/test_webui.py -q` (20 passed), `pytest tests -q` (190 passed
  trước khi thêm test mới)
- Result: Job `20260828_175121_dy_7638973945265998068` thực ra đã render xong
  (`output/7638973945265998068_vi.mp4`, 720×1280, 398.9 s, h264+aac) — đã chuyển sang
  `done`. Job `20260828_183529_dy_7660107608901099599` bị cắt giữa chừng → `error`.
- Known issues: File 235 MB (~4.7 Mbps) cho clip 6.6 phút là khá nặng để đăng Reels.
- Next step: Không restart Web UI khi đang có job chạy; nếu buộc phải, job dở sẽ tự
  được đánh dấu lại ở lần khởi động sau.

## 2026-08-29 (Whisper bịa phụ đề trên clip chỉ có nhạc)

- **Phase:** 16 (chất lượng ASR)
- **What changed:**
  - **Triệu chứng:** kênh 2 (Thể dục) có clip không lời tiếng Trung nhưng output vẫn ra sub/lồng tiếng "Nhóm phụ đề tiếng Trung". Transcript thật: một segment duy nhất `中文字幕小组`, clip khác là `中文字幕提供者不得翻唱或使用。` — đây là ảo giác kinh điển của Whisper trên nhạc/im lặng, lấy từ credit phụ đề trong dữ liệu huấn luyện.
  - `core/transcriber.py`: hai lớp lọc. (1) `drop_hallucinated_segments` bỏ cue khớp mẫu credit phụ đề (字幕 / 翻译 / 订阅 / 点赞 / 打赏 / 明镜 / "Thank you"…). (2) Trong lúc thu segment, bỏ cue mà **chính Whisper nghi ngờ** — `no_speech_prob > WHISPER_MAX_NO_SPEECH_PROB (0.6)` **và** `avg_logprob < WHISPER_MIN_AVG_LOGPROB (-1.0)`; hai điều kiện phải cùng đúng để không cắt nhầm thoại thật.
  - `transcribe_audio` khi bị lọc sạch **trả list rỗng** thay vì lỗi (chỉ raise khi Whisper không ra segment nào — file câm/hỏng).
  - `core/pipeline.py`: `_finish_without_speech` — clip không có lời thì **copy nguyên video gốc** ra output, bỏ qua dịch/TTS/sub, đánh dấu `no_speech=true`. `PipelineResult.ass/.srt` nay có thể `None`.
- **Files changed:** `core/transcriber.py`, `core/pipeline.py`, `config.py`, `tests/test_transcriber.py`, `tests/test_pipeline.py`
- **Tests run:** `pytest` — **190 passed**. Test mới: clip toàn cue đáng ngờ → rỗng thay vì lỗi; cue tự tin vẫn giữ; lọc đúng 4 mẫu ảo giác thật và giữ câu thoại thật; pipeline clip nhạc → copy video gốc, không gọi translate/subtitle/render.
- **Result:** Kiểm tra bộ lọc trên đúng các chuỗi lấy từ transcript hỏng: bỏ `中文字幕小组`, `中文字幕提供者不得翻唱或使用。`, `请订阅我的频道`; giữ `这台车我洗了三个小时`, `付出了多少 身材知道`.
- **Known issues:** Lời **bài hát** (vd "I love you, almost for a beat") không khớp mẫu credit; chỉ lớp `no_speech_prob`/`avg_logprob` chặn được, chưa xác minh trên clip thật. Các job đã lỗi/đã xuất trước đó **không** tự chạy lại.
- **Next step:** Chạy lại vài clip kênh Thể dục để xác nhận không còn sub bịa.

## 2026-08-29 (Sửa lỗi «Unsupported URL» khi lấy danh sách kênh)

- **Phase:** 16 (Douyin listing)
- **What changed:**
  - **Chẩn đoán:** yt-dlp 2026.08.19 không còn extractor trang user Douyin — `--list-extractors` chỉ có `Douyin` (video đơn), nên mọi link `/user/<sec_uid>` đều `ERROR: Unsupported URL` rồi rơi về generic. Gọi HTTP thuần với 70 cookies + header giống Edge cũng chỉ nhận 6 KB trang `验证码中间页`: Douyin ký request danh sách bằng `a_bogus` sinh trong JS của trang.
  - `core/douyin_source/strategies/browser.py` (mới): Chromium qua Playwright mở trang kênh bằng **profile bền** `temp/douyin_browser` + cookies người dùng, nghe event `response` để bắt JSON `aweme/post` mà chính trang gọi, cuộn tới khi đủ số video hoặc feed ngừng lớn (dừng sau 4 vòng không thêm). Gặp captcha ở chế độ ngầm thì mở lại cửa sổ hiện để người dùng tự xác minh rồi đi tiếp — **không dùng dịch vụ giải captcha**.
  - `discovery.list_account_videos`: browser là chiến lược chính, yt-dlp là dự phòng; khi cả hai hỏng thì báo lỗi của browser vì nó mới là thông điệp hành động được.
  - `resolver`: link kênh copy từ app mang `?from_tab_name=main&vid=…` (mở đè một video) — nay cắt query, chuẩn hoá về `/user/<id>`.
  - `config.py`: `DOUYIN_LIST_STRATEGY` (browser|ytdlp), `DOUYIN_BROWSER_HEADLESS`, `DOUYIN_BROWSER_TIMEOUT_S`, `DOUYIN_BROWSER_PROFILE_DIR`, `DOUYIN_BROWSER_LOGIN_WAIT_S`. `requirements.txt`: thêm `playwright`.
  - `scripts/probe_user_page.py`: chạy thử chiến lược browser cho một link kênh khi cần chẩn đoán.
- **Files changed:** `core/douyin_source/strategies/browser.py`, `core/douyin_source/discovery.py`, `core/douyin_source/resolver.py`, `config.py`, `requirements.txt`, `scripts/probe_user_page.py`, `tests/test_douyin_source.py`
- **Tests run:** `pytest` — **184 passed**. Test mới: đọc JSON danh sách của trang, cắt query khỏi link kênh, browser đi trước rồi mới fallback yt-dlp, lỗi browser thắng khi cả hai hỏng.
- **Result:** Chạy thật trên kênh người dùng gửi. Lần đầu Douyin hỏi xác minh → cửa sổ mở, xác minh xong đọc được 21 video. Lần sau **chạy ngầm 15 giây, thấy 39 video**, không cần cửa sổ (profile giữ session). `discover_account_catalog` trả 10 video đúng thứ tự cũ trước.
- **Known issues:** Cần cài Chromium một lần (`python -m playwright install chromium`, ~200 MB). Nếu cookies hết hạn, lần chạy đầu sẽ lại mở cửa sổ xác minh.
- **Next step:** Thêm kênh trên `#/kenh` và chạy thử một ngày.

## 2026-08-28 (UI xoay quanh kênh — landing menu kênh)

- **Phase:** 16 (UI theo kênh)
- **What changed:**
  - **Mỗi kênh có cấu hình riêng.** `ChannelConfig{url, name, daily_limit, audio_mode, quality_preset, gemini_polish, pause_for_review, enabled}` thay cho một bộ tuỳ chọn dùng chung; `FeedConfig.channels` giữ danh sách. `channel_urls` / `channel_url` còn lại dưới dạng property nên code cũ vẫn chạy. `FeedConfig.from_dict` đọc file cũ (một kênh, hoặc `channel_urls` phẳng) và biến các tuỳ chọn toàn cục cũ thành mặc định cho từng kênh, nên nâng cấp không âm thầm đổi cách kênh đang chạy.
  - `channel_id_for(url)` — slug + 6 ký tự sha1 — làm định danh ổn định cho route và cho artifact của job.
  - `run_channel_feed(only_channel_id=...)` chạy đúng một kênh (nút "Chạy kênh này"), bỏ qua kênh `enabled=False`, và mỗi kênh dùng preset/âm thanh của chính nó. Job ghi thêm `feed_channel_id` / `feed_channel_name`.
  - `add_channel` / `update_channel` / `remove_channel` trong `core/channel_feed.py`; xoá kênh dọn luôn tiến độ của kênh đó trong state.
  - `webui.py`: `GET/POST /api/channels`, `GET/POST/DELETE /api/channels/{id}` (kèm tóm tắt: số MP4 đã xuất, số video chờ, lỗi gần nhất); `/api/library?channel_id=` lọc theo kênh; `/api/feed/refresh-catalog` và `/api/feed/run` nhận `channel_id`.
  - **UI:** landing `#/kenh` là lưới thẻ kênh + nút "Thêm kênh"; `#/kenh/<id>` mở trang kênh (cấu hình riêng, hàng đợi Douyin, danh sách MP4 của kênh kèm nút **Tải MP4** để đăng Reels); `#/dich-le` giữ chỗ dịch một link lẻ. Link `#/pc-setup/videos` kiểu cũ vẫn về trang dịch lẻ.
- **Files changed:** `core/channel_feed.py`, `webui.py`, `webui_static/index.html`, `tests/test_channel_feed.py`, `tests/test_webui.py`
- **Tests run:** `pytest` — **180 passed**. Test mới: mỗi kênh giữ cấu hình riêng, config cũ thành mặc định cho kênh, channel_id ổn định/không trùng, chạy một kênh, bỏ qua kênh tắt, hai kênh chạy hai preset khác nhau, CRUD kênh qua API, chặn vượt trần kênh, library lọc theo kênh.
- **Result:** Kiểm tra trình duyệt (port tạm 8901): thêm kênh → mở trang kênh → đổi "Chất lượng" sang Nhanh → lưu → quay lại landing → mở lại vẫn là Nhanh → xoá kênh. Không có lỗi JavaScript.
- **Known issues:** Job cũ (trước thay đổi này) không có `feed_channel_id` nên không hiện trong trang kênh; chúng vẫn xem được ở `/api/library` không lọc. Chưa có nút đăng thẳng lên Facebook Reels — vẫn tải file thủ công.
- **Next step:** Chạy thật 5 kênh Douyin rồi nghe/xem output.

## 2026-08-28 (Feed nhiều kênh — thử 5 kênh)

- **Phase:** 15 → 16 (feed đa kênh)
- **What changed:**
  - `core/channel_feed.py`: `FeedConfig.channel_urls` (tối đa `FEED_MAX_CHANNELS=5`, nhận list / chuỗi nhiều dòng / dấu phẩy, bỏ trùng, giữ thứ tự); `FeedState.channels` map url → `ChannelProgress{catalog, cursor, last_error}`; `refresh_catalog(cfg, url)` + `refresh_all_catalogs`; `pick_next_metas(cfg, state, url)`; `run_channel_feed` lặp từng kênh và **cô lập lỗi theo kênh**.
  - Feed chạy đúng preset **Xịn**: `_preset_model` + `_preset_artifacts` lặp lại đúng các knob mà UI dùng, truyền qua tham số `artifacts` mới của `run_pipeline` (merge vào `status.artifacts`, base thắng prior).
  - `FEED_DAILY_LIMIT` 4 → **3 mỗi kênh**; mặc định `audio_mode` của feed `keep_music` → `duck` cho khớp mặc định mới.
  - `webui.py`: `/api/feed` trả thêm `channels[]`; `/api/feed/refresh-catalog` nhận `channel_url` tuỳ chọn (bỏ trống = làm mới tất cả) và trả tóm tắt từng kênh.
  - UI: textarea nhiều dòng "mỗi dòng một kênh", nhãn "Video mỗi kênh / ngày", dòng gợi ý tự tính giờ máy chạy, khu "Hàng đợi theo kênh" hiển thị từng kênh với số video còn chờ và lỗi riêng. Không ghi đè textarea khi người dùng đang gõ.
- **Files changed:** `core/channel_feed.py`, `core/pipeline.py`, `config.py`, `webui.py`, `webui_static/index.html`, `tests/test_channel_feed.py`, `tests/test_webui.py`
- **Tests run:** `pytest` — **171 passed**. Test mới: chạy hết mọi kênh theo thứ tự, một kênh hỏng không chặn kênh sau, feed dùng đúng knob preset Xịn, mỗi kênh giữ con trỏ riêng, đọc được config một-kênh kiểu cũ, cắt đúng 5 kênh, `/api/feed` trả từng kênh.
- **Result:** Kiểm tra thật trên trình duyệt (bản Web UI tạm ở cổng 8899, không đụng bản đang mở): dán 3 link → lưu → UI hiện 3 khối kênh riêng, gợi ý đổi thành "3 kênh × 3 clip ≈ 1.6 giờ máy chạy mỗi ngày", không lỗi JavaScript.
- **Known issues:**
  - Chưa chạy feed thật với kênh Douyin thật ở chế độ nhiều kênh — mới chỉ test bằng mock và UI.
  - `feed_state.json` kiểu cũ không migrate (cố ý, xem DECISIONS); lần chạy đầu sẽ quét lại catalog.
  - Vẫn tuần tự: 5 kênh × 3 clip ≈ 2,5 giờ máy mỗi ngày.
- **Next step:** Người dùng dán 5 link kênh thật, bấm «Làm mới danh sách» rồi «Chạy hôm nay».

## 2026-08-28 (Benchmark 1 clip + Edge TTS treo vô hạn + dọn dữ liệu)

- **Phase:** 15 (chuẩn bị quy mô nhiều kênh)
- **What changed:**
  - Xoá toàn bộ video cũ theo yêu cầu: `output/`, `temp/jobs/`, `temp/douyin/`, `input/` và ~110 MB file thử nghiệm còn sót trong `temp/` (964 MB → 10 KB). Giữ cookies, `feed_config.json`, `local_secrets.env`, `douyin_state.json`, `cuda_probe.json`.
  - UI theo mặc định mới: chip header "Giữ nhạc" → "Lồng tiếng đè"; gợi ý ô âm thanh nêu rõ tách nhạc chậm hơn ~20 phút/clip; bỏ nhắc Demucs trong thông báo tiến trình.
  - `scripts/benchmark_clip.py` (mới): đo thời gian từng giai đoạn cho một clip, in tỉ lệ so với realtime và ước tính giờ máy cho 90 clip/ngày. Ép UTF-8 cho stdout vì console Windows cp1252 làm crash bảng kết quả ở ký tự "đ".
  - **Bug thật phát hiện qua benchmark:** `edge_tts.Communicate.save()` không có timeout. Lần chạy đầu treo **16 phút** ở đúng một câu (`utt_0015_raw.mp3` 0 byte) và không bao giờ tự thoát. Bọc `asyncio.wait_for` với `TTS_EDGE_ATTEMPT_TIMEOUT_S` (mặc định 25 s). Lần chạy sau: hai câu hết giờ đúng như dự kiến rồi phục hồi ở lần thử 2.
  - `AGENTS.md` + `docs/DECISIONS.md`: ghi mặc định lồng tiếng đè, lý do bỏ Demucs mặc định (bị cho ăn track ASR 16 kHz), và luật CUDA phải qua probe thật.
- **Files changed:** `scripts/benchmark_clip.py`, `scripts/show_transcript.py`, `core/tts.py`, `core/translator.py`, `config.py`, `tests/test_tts.py`, `tests/test_translator.py`, `webui_static/index.html`, `AGENTS.md`, `docs/DECISIONS.md`, `docs/PROGRESS.md`, `docs/TODO.md`
- **Tests run:** `pytest` — **162 passed**. Test mới: `test_synthesize_edge_times_out_a_stalled_attempt`, `test_schedule_keeps_cues_ordered_at_the_end_of_the_clip`, `test_translate_segments_sends_only_the_cue_itself`
- **Result:** cùng một clip **70,9 s**, đo cả hai preset trên CPU.

  | giai đoạn | Xịn (medium, 19 câu) | Nhanh (small, 32 câu) |
  |---|---|---|
  | ASR | 2 ph 50 | 1 ph 10 |
  | MT (+Gemini ở Xịn) | 43 s + 43 s | 1 ph 21 |
  | TTS | 2 ph 55 | **6 ph 30** |
  | Render | 3 ph 46 (có blur) | 1 ph 00 (không blur) |
  | **Tổng** | **~11 ph — 9,3× realtime** | **~10 ph — 8,5× realtime** |

  Preset Nhanh gần như **không nhanh hơn**: ASR tiết kiệm được 100 s thì TTS mất thêm 215 s, vì model `small` cắt thành 32 câu ngắn thay vì 19.
- **Known issues:**
  - **Edge TTS là nút thắt lớn nhất, không phải ASR.** Mỗi câu tốn **8–15 giây** dù âm thanh chỉ dài 2–3 giây; đó là chi phí mạng cố định và hiện đang chạy **tuần tự** (`_run_all` gọi từng câu một để tránh rate limit). Chạy song song 4 luồng sẽ cắt được ~4–5 phút mỗi clip.
  - Render: 3 lớp `boxblur` che sub cũ tốn thêm ~166 s cho clip 71 s (3 ph 46 so với 1 ph 00 khi tắt).
  - Với nhịp 90 clip/ngày, ~10 phút/clip là **15 giờ máy** — không khả thi nếu không song song hoá TTS và bật NVENC/CUDA.
  - Google MT trả "No translation was found" cho nhiều câu, cascade rơi xuống MyMemory — tốn ~30 s mỗi lần thử lại.
  - Chất lượng âm thanh của bản này **chưa được nghe kiểm chứng**.
- **Bug tiếp theo do người dùng phát hiện khi xem bản Nhanh** ("sub như cứt, bị lặp lại"):
  - **MT rò ngữ cảnh.** `with_prev_context` nhồi `上文：<câu trước>（<bản dịch trước>）` vào trước mỗi cue. Google/MyMemory không phải LLM nên dịch luôn cả dòng đó và trả về "Ảnh trên: <câu trước>…", khiến **mọi phụ đề hiển thị nội dung câu liền trước**. Preset Xịn trông ổn chỉ vì Gemini viết lại và che lỗi. Đã gỡ bỏ; test cũ `test_translate_segments_adds_context_for_cascade` vốn **khẳng định chính hành vi sai** nên được thay bằng test hồi quy kiểm tra cue 2 không chứa cue 1.
  - **Sub lệch thứ tự ở cuối clip.** Backlog TTS đẩy câu cuối vượt thời lượng; code chỉ kẹp `end` nên sinh `end (70.9) < start (72.3)` và `write_ass` ném `SubtitleError`, job chết ở 88%. Nay kẹp cả `start`.
  - Chạy lại preset Nhanh sau khi vá: sub sạch, không lặp, ra MP4 (`output/nhanh_fast_sach.mp4`). Tổng **7 ph 18** cho clip 71 s (**6,2× realtime**): dịch 175 s, TTS 144 s, ASR 55 s, render 60 s. Thời gian TTS và MT dao động mạnh theo mạng (TTS đo được 138 s / 390 s / 144 s giữa các lần chạy cùng preset).
- **Next step:** Người dùng chọn hướng: bật NVENC + CUDA (gỡ ~60% thời gian), hoặc hàng đợi đa kênh, hoặc auto upload Facebook Reels.

## 2026-08-28 (Bug filter: nhánh giọng nối 2 nơi → lồng tiếng bị đè mất)

- **Triệu chứng:** user “chỉ nghe tiếng gốc, không thấy lồng tiếng”, dù đo được dub có mặt trong mix.
- **Nguyên nhân:** trong `build_dub_mix_filter`, pad `[speech]` được nối **hai lần** — làm sidechain key cho `sidechaincompress` và làm input cho `amix`. FFmpeg không cho một output pad nối 2 input pad; kết quả không xác định. Đo thực tế trên 20s: graph sai peak **−0,2 dB** vs graph đúng (`asplit`) **−5,2 dB** → alimiter nén liên tục, giọng VI bị đè xuống dưới nhạc.
- **Fix:** tách `speech_body` rồi `asplit=2[speech][speechkey]`; sidechain dùng `[speechkey]`, amix dùng `[speech]`. Nhánh không-duck giữ `[speech]` như cũ.
- **Chọn tỉ lệ:** dựng 3 mẫu A/B/C trong `output/mau/` cho user nghe (bed 0.22/0.12/0.06 × dub 1.12/1.6/2.0). User chọn **A** = `DUB_ORIGINAL_VOLUME=0.22`, `DUB_TTS_VOLUME=1.12` (giữ mặc định hiện tại, chỉ khác là graph đã đúng).
- **Files:** `core/audio_mix.py`
- **Tests run:** `pytest -q` — 160 passed
- **Cách chẩn đoán (ghi lại để tái dùng):** cắt mẫu từng lớp vào `output/mau/` (TTS thuần → dub track → output) rồi hỏi user lớp nào mất tiếng; và trừ tín hiệu `[bản mix] - [chỉ nhạc]` bằng `volume=-1` + `amix` để xác nhận dub có thực sự vào mix

---

## 2026-08-28 (Bỏ tách nhạc làm mặc định — chuyển sang lồng tiếng đè)

- **Triệu chứng:** user báo tiếng “rè rè, không ra tiếng người”.
- **Nguyên nhân:** Demucs được cho ăn `audio.wav` — bản **16 kHz mono** trích cho ASR — trong khi video gốc là 44100 Hz stereo. Nhạc nền mất sạch dải trên 8 kHz → đục, rè. Đã loại trừ loudnorm bằng đo đạc: bỏ loudnorm chỉ đổi nền nhiễu 4 dB (−33,8 vs −29,4 dB).
- **Fix kỹ thuật:** `extract_audio` nhận `sample_rate`/`channels`; pipeline trích riêng `audio_hq.wav` (44100/stereo, `MUSIC_SEPARATION_*`) cho Demucs, ASR vẫn dùng bản 16 kHz. Có fallback về track cũ nếu trích lỗi. Thêm `JobPaths.audio_hq`.
- **Quyết định sản phẩm (user 2026-08-28):** **không cần lọc tiếng gốc nữa** → mặc định chuyển sang **lồng tiếng đè** (`duck`). Preset Nhanh/Chuẩn/Xịn đều dùng `duck`; `keep_music` (Demucs) lùi xuống tuỳ chọn nâng cao. `_parse_audio_mode` mặc định `duck`, API `audio_mode` mặc định `duck`, `LS_PRESET` bump `v4`. Lợi: tiết kiệm ~20 phút/clip, hết rè.
- **Mức nền:** `DUB_ORIGINAL_VOLUME` 0.06 → **0.22** (user chọn) — nền nghe được, sidechain duck vẫn hạ khi có thoại VI.
- **Files:** `core/audio.py`, `core/pipeline.py`, `config.py`, `webui.py`, `webui_static/index.html`, `tests/test_pipeline.py`
- **Tests run:** `pytest -q` — 160 passed (thêm `test_demucs_gets_full_bandwidth_audio_not_the_asr_track`)
- **Verify thật:** render lại job `20260828_084353` ở chế độ duck 22% → `output/dy_7667875888881642467_vi.mp4` 238,6 MB; mức âm đều −18 đến −21 dB suốt 0–200s (trước đây im −91 dB từ giây 60). Render riêng mất ~2 phút vì tái dùng `dub.wav`
- **Known issues:** 2 câu Edge TTS câm vẫn còn trong bản này (fix retry áp dụng từ lần chạy mới); nhánh `keep_music` nay dùng `audio_hq` nhưng **chưa được nghe kiểm chứng**

---

## 2026-08-28 (Lỗi gốc: lồng tiếng bị kéo sớm cả trăm giây)

- **Triệu chứng:** user báo output “đéo có tiếng”. Đo `dub.wav` từng 30s: có tiếng 0–60s, còn 60–434s im tuyệt đối (−91 dB).
- **Nguyên nhân:** `_schedule_natural_clips` cho phép kéo một câu sớm vào khoảng trống phía trước mà **không giới hạn khoảng cách**. Gặp khoảng lặng 94s, câu ở 121.98s bị đặt tại 23.88s (log: `TTS segment 4 @ 121.98-125.50 (audio 23.88-30.17)`), 4 câu chồng lên nhau ở đầu video. Đây cũng là nguyên nhân “sub không khớp lồng tiếng” báo hôm 2026-08-27, không phải lỗi ASR clamp.
- **Fix:** thêm `TTS_MAX_PULL_EARLY_S` (0.6s) — một câu chỉ được bắt đầu sớm hơn mốc gốc tối đa 0,6s; thay `earliest` bằng `floor_start` ở mọi nhánh chọn vị trí. Thêm reuse `instrumental.wav` trong `core/pipeline.py` để chạy lại không tốn 20 phút Demucs.
- **Files:** `core/tts.py`, `core/pipeline.py`, `config.py`, `tests/test_tts.py`
- **Tests run:** `pytest -q` — 159 passed. Test `test_schedule_never_pulls_line_across_long_silence` tái hiện đúng ca thật: chạy với `TTS_MAX_PULL_EARLY_S=999` (hành vi cũ) → fail “line dragged 99.4s early”; với fix → pass
- **Verify thật:** render lại job `20260828_084353` (8 phút nhờ reuse instrumental) → `dub.wav` mới có tiếng ở 0–40s và 120–160s, khớp hai cụm thoại thật; `output/dy_7667875888881642467_vi.mp4` 238,6 MB, job `done`
- **Điều tra phụ (bác bỏ):** thử ASR trên `vocals.wav` do Demucs tách → 25 câu / phủ tới 427s (so với 8 câu / 139s). Nhưng phần lớn câu thêm là **lời bài hát** nền + `哈哈哈` ảo giác. Clip này thực sự chỉ có ~30s thoại. Kết luận: **không** đổi thứ tự Demucs→ASR, sẽ khiến tool dịch cả lời nhạc
- **Known issues:** 2 câu Edge TTS câm trong bản này (fix retry chỉ áp dụng từ lần chạy sau)

---

## 2026-08-28 (Heartbeat cho Demucs — hết báo treo nhầm)

- **What changed:** Job `20260828_084353_dy_7667875888881642467` hiện badge “có thể treo” ở bước `separate` 78%, nhưng tiến trình Demucs thật sự đang chạy (PID riêng, ~2900s CPU, 2GB RAM). Nguyên nhân: `separate_instrumental` gọi `subprocess.run` chặn nên không có heartbeat suốt hàng chục phút. Đổi sang `_run_demucs` dùng `Popen` + poll 1s, gọi `on_heartbeat` mỗi 20s; pipeline truyền `_separate_heartbeat` ghi `status.json`. Vì cả ASR lẫn Demucs đã beat 20s nên siết ngưỡng stale: transcribe 150→120s, separate 600→180s (im lặng giờ đúng là treo thật).
- **Files:** `core/separator.py`, `core/pipeline.py`, `config.py`, `tests/test_separator.py`, `docs/PROGRESS.md`
- **Tests run:** `pytest -q` — 157 passed (thêm `test_separate_emits_heartbeats_while_running`)
- **Result:** pass
- **Known issues:** Edge TTS trả “No audio was received” cho 2/8 câu trong job này → clip câm 16KB; cần retry/đổi giọng. Demucs CPU cho audio 7,2 phút mất hàng chục phút — chưa có % chi tiết, chỉ có heartbeat
- **Next step:** Job đang chạy vẫn dùng code cũ (không heartbeat); để nó chạy xong rồi restart Web UI để áp fix
- **Kết quả job:** chạy xong lúc 16:27 → `output/dy_7667875888881642467_vi.mp4` (238 MB, h264 720x1280, aac 48kHz, 433,9s). Demucs mất 20 phút 17 giây cho audio 7,2 phút → xác nhận badge treo trước đó là báo nhầm, không phải lỗi
- **Sửa kèm:** Edge TTS retry 4 nấc (2 lần cấu hình gốc → bỏ rate/pitch → đổi giọng `TTS_EDGE_VOICE_FALLBACK=vi-VN-HoaiMyNeural`) thay vì 1 retry rồi ghi im lặng; `config.py` + `core/tts.py` + test `test_synthesize_edge_recovers_by_switching_voice`. Suite: 158 passed
- **Còn ngờ:** ASR chỉ ra 8 câu cho clip 7,2 phút, hở lớn giữa 27,77s và 121,98s — cần user nghe xác nhận đoạn giữa có thoại không

---

## 2026-08-28 (Sửa job ASR treo — CUDA giả khả dụng)

- **What changed:** Job `20260828_064103_dy_7675981225874769326` treo 17 phút ở `transcribe` với CPU ~0%. Log cho thấy Whisper nạp `device=cuda compute_type=float16` vì `ctranslate2.get_cuda_device_count() > 0`, nhưng decode chết/treo do thiếu `cublas64_12.dll`. Thêm `core/cuda_probe.py`: chạy một decode `tiny` trên CUDA trong process con có timeout 90s, cache verdict theo phiên bản ctranslate2 (`temp/cuda_probe.json`) → `auto` chỉ chọn GPU khi decode thật chạy được. Ngoài ra: nạp model ưu tiên `local_files_only=True` (cache) để không phụ thuộc HTTP tới Hugging Face; đặt `HF_HUB_ETAG_TIMEOUT=10`/`HF_HUB_DOWNLOAD_TIMEOUT=60`; heartbeat ASR chạy theo timer 20s (thread nền) nên UI phân biệt được “đang giải mã” vs “treo”, không chỉ beat khi có segment.
- **Files:** `core/cuda_probe.py` (mới), `core/transcriber.py`, `config.py`, `tests/test_transcriber.py`, `docs/PROGRESS.md`, `docs/TODO.md`
- **Tests run:** `pytest -q --ignore=tests/test_renderer.py` — 143 passed; probe thật trên máy này: `cuda_usable = False` (`cublas64_12.dll` not found) → resolve về `('cpu','int8')`; ASR CPU medium beam 5 trên audio 71s = ~126s, 18 segment
- **Result:** pass
- **Known issues:** GPU vẫn không dùng được đến khi cài CUDA/cuBLAS 12 runtime; xoá `temp/cuda_probe.json` để probe lại sau khi cài
- **Next step:** kill process Web UI đang treo, restart, tick **Tải lại** và chạy lại link

---

## 2026-08-28 (Tốc độ pipeline)

- **What changed:** Preset Chuẩn → ASR small + duck (tránh Demucs); beam 3/1/5 theo preset; fast bỏ Gemini; tái dùng audio/transcript khi chạy lại; sửa Gemini overwrite transcript; blur render nhẹ hơn
- **Files:** `config.py`, `core/pipeline.py`, `core/transcriber.py`, `webui.py`, `webui_static/index.html`, `tests/test_webui.py`
- **Tests run:** pytest — 152 passed
- **Result:** pass
- **Known issues:** GPU cần ctranslate2 CUDA (torch.cuda không dùng fallback)
- **Next step:** restart Web UI; chọn preset Nhanh/Chuẩn; tick Tải lại + chạy lại job cũ sẽ skip ASR nếu còn transcript

---


- **Phase:** 15 / Web UI
- **What changed:** Layout 3 cột chung cho tab ①② (công cụ | video+tiến trình | đã xuất); badge trạng thái đang chạy/treo/lỗi; API `live_state`/`stale`; heartbeat ASR cập nhật `status.json`; Gemini lỗi → skip polish + warning thay vì kill job
- **Files:** `webui_static/index.html`, `webui.py`, `config.py`, `core/pipeline.py`, `core/transcriber.py`, `tests/test_webui.py`
- **Tests run:** `pytest` — 152 passed
- **Result:** pass
- **Known issues:** treo thật (process die) vẫn cần restart Web UI; CUDA Whisper chưa fix
- **Next step:** user Ctrl+F5 + restart Web UI; thử preset Nhanh nếu ASR lâu

---

- **Next:** `GEMINI_API_KEY` + cấu hình kênh `#/pc-setup/daily`, chạy thử feed

---

- **Next:** chạy job mới để nghe mix mới (sidechain duck)

---

## 2026-08-27 (Audio output polish)

- **What changed:** Sidechain duck nhạc nền khi có lời VI; compressor + high-pass trên TTS; loudnorm -16 LUFS; AAC 192k 48kHz
- **Files:** `core/audio_mix.py`, `core/mixer.py`, `core/renderer.py`, `config.py`
- **Tests:** pytest audio_mix + mixer passed

---

## 2026-08-27 (Phase 15 — kênh tự động + Gemini + menu)

- **Phase:** 15
- **What changed:** Feed kênh Douyin hàng ngày (3–4 video, dưới→lên); Gemini polish sau MT; UI menu `#/feed` `#/dub` `#/pages`; APIs `/api/feed/*`; scheduler
- **Files:** `core/channel_feed.py`, `core/translator_gemini.py`, `webui.py`, `webui_static/index.html`, `config.py`
- **Tests:** `pytest` **148 passed**
- **Setup:** env `GEMINI_API_KEY`; `docs/PHASE15_PLAN.md`

---

## 2026-08-28 (Full technical audit — CURRENT_STATE + SYSTEM_AUDIT)

- **What:** Static repo audit + `pytest` 151 passed; **no application code changed**
- **Docs:** `docs/CURRENT_STATE.md`, `docs/SYSTEM_AUDIT.md`
- **Verified:** Pipeline e2e modular; segment TTS timing; feed catalog window (not full sync); UI PC.Setup 2-tab; persistence JSON-only
- **Findings:** `config.LOG_FILE` missing (CLI risk); Gemini fail stops job; no mid-pipeline resume; Douyin/Demucs/Edge network deps


- **Fix:** Default `GEMINI_MODEL` → `gemini-3.6-flash` (Google retired `gemini-2.0-flash` → HTTP 404)
- **Files:** `config.py`, `core/translator_gemini.py`


- **What changed:** Tab ② gộp form + danh sách + player; bấm Xem không đổi tab; route `#/pc-setup/videos`
- **Files:** `webui_static/index.html`, docs, tests


- **What changed:** Gộp tab Dịch + Thư viện → **② Dịch & xem** (danh sách trái, player phải); bấm Xem hiện video ngay bên cạnh
- **Files:** `webui_static/index.html`, `scripts/launch_webui.ps1`, `tests/test_webui.py`

## 2026-08-27 (UI tối giản)

- **What changed:** Gộp header + menu; trang feed 2 cột gọn; dub form gọn (preset + «Tùy chọn thêm»); bỏ menu «Trang khác»; palette/spacing cân đối
- **Files:** `webui_static/index.html`
- **Tests:** `pytest tests/test_webui.py` passed


- **What changed:** Logo robot spider mới → `assets/app.png`, `app.ico`, sizes 32–256; `app_brand_source.jpg`; UI header `cover` 52px; shortcut Desktop cập nhật; `scripts/refresh_app_icons.py`
- **Tests:** `pytest` webui passed

---

## 2026-08-27 (Session wrap — F5 theo dõi + e2e job #2)

- **Phase:** 14 polish / ops
- **What changed:**
  - UX: sau F5 job vẫn chạy server-side; thêm nút **Theo dõi** trong thư viện + tự nối poll khi `running` sau load trang
  - Live verified: job `20260827_062524_dy_7675829736165084468` — Douyin ingest → ASR → MT → review → Demucs keep-music (78% separate lâu) → TTS → MP4 `output\dy_7675829736165084468_vi.mp4` (41 cues, `instrumental.wav` artifact)
  - User F5 tại ~78%: pipeline không dừng; UI cũ không có nút theo dõi (đã fix)
- **Files:** `webui_static/index.html`, `docs/*`
- **Tests run:** `python -m pytest -q` → **143 passed**
- **Known issues:** Demucs bước separate chậm; Windows App Control có thể chặn lameenc; B9 retry-duck chưa có
- **Next step:** listen-check 2 output; optional retry-duck UI

---

## 2026-08-27 (Phase 14.2–14.4 — review UX + output depth)

- **Phase:** 14.2–14.4
- **What changed:**
  - UI: stage timeline; lọc cue; video nguồn + seek khi click cue; tab mobile 3 cột; glossary editor; mix sliders; multi-job ingest banner
  - Output: MT context cue trước (online/cascade); ASS Segoe UI + PlayRes theo video; 9:16 margin/font/chars; preset Xịn → `TTS_EDGE_RATE_QUALITY`; mix volumes per-job artifacts
  - API: `/api/glossary`, `/api/jobs/{id}/source`, library hides dead outputs; preview inline (no flicker)
- **Files:** `webui_static/index.html`, `webui.py`, `core/pipeline.py`, `core/subtitle.py`, `core/translator.py`, `core/tts.py`, `core/ffmpeg_utils.py`, `config.py`, tests
- **Tests run:** `python -m pytest -q` → **143 passed**
- **Known issues:** Demucs/lameenc on locked-down Windows; B9 retry-duck button not shipped
- **Next step:** user listen-check; optional retry-duck UI

---

## 2026-08-27 (Library cleanup + video preview)

- **Root cause:** Thư viện đọc `temp/jobs` (6 job cũ); output MP4 đã xóa nhưng metadata còn; preview `<video src>` lỗi với attachment / stream
- **Fix:** Lọc library — ẩn job `done`/`error` không còn file output; xóa 5 job folder cũ; preview qua `fetch` + blob URL; output API inline vs `?download=1`
- **Kept:** job `20260826_205509_dy_7651865883795191195` + `dy_7651865883795191195_vi.mp4`

---

## 2026-08-27 (Phase 14.1b — UI font + layout)

- **What changed:** Be Vietnam Pro + Segoe UI; căn lề form/grid; sửa nested label; review textarea `.value`; thư viện 2 cột
- **Tests:** webui pytest passed

---

## 2026-08-27 (Phase 14.1 — UI health + presets)

- **What changed:** `/api/health` probes FFmpeg/cookies/Demucs/lameenc; UI health chips; preset Nhanh/Chuẩn/Xịn/Chỉ sub + localStorage; library `stale` badge; review highlight CJK leak; `temp/glossary_user.json` merge; MT polish punctuation
- **Files:** `core/system_health.py`, `webui.py`, `webui_static/index.html`, `config.py`, `core/translator_glossary.py`
- **Tests:** `pytest` 133+ passed (webui + system_health + translator)
- **Next:** 14.2 review filter + stage timeline; subtitle font Việt in ASS

---

## 2026-08-27 (Session wrap — Douyin e2e + UI hardening)

- **Phase:** 13 polish / ops
- **What changed:**
  - Live verified: `temp/douyin_cookies.txt` + Douyin video → review → TTS → MP4 (job `20260826_205509_dy_7651865883795191195`)
  - UI 3 cột `#577590` / `#FFD8BE`; `extract_douyin_url`; NOTE `/note/` rejected; dedupe VI message + tick Tải lại
  - Cookies: extension export path; `douyin_cookies.txt.txt` fallback; `export_douyin_cookies.ps1`; no default `--cookies-from-browser` on shortcut
  - `launch_webui.ps1` parse fix + stale server recycle when `/api/library` missing
  - Pipeline: Demucs fail → auto duck fallback when `lameenc` blocked (Windows App Control)
  - UI: `watchJob` poll; library “Xem” syncs column 2; continue double-click handled
- **Tests run:** `python -m pytest` → **127+ passed** (incl. Demucs fallback)
- **Known issues:** Demucs/lameenc on locked-down Windows; stale `running` in library after webui restart; Douyin NOTE not supported
- **Next step:** Optional Demucs/policy; user listen-check output; glossary MT

---

## 2026-08-27 (Fix stale webui + cookies UX + UI 3 cột)

- **Stale webui:** Old process lacked `/api/library` → 404; `launch_webui.ps1` recycles port 8765
- **Cookies:** Prefer `temp/douyin_cookies.txt`; Edge/Chrome live DB unreliable (DPAPI)
- **UI:** 3-column overview; extract URL from share paste
- **Phase 13 core:** `core/douyin_source/` + yt-dlp + CLI/UI ingest + library
- **Tests:** 125+ passed at Phase 13 land; live e2e completed in session wrap above

---

## 2026-08-27 (Policy: Douyin ingestion mandatory)

- **Phase:** Docs / rules
- **What changed:** Reversed project-self-imposed ban on Douyin scrape. Updated `.cursor/rules/00-core.mdc`, `02-security.mdc`, `01-architecture.mdc`, `AGENTS.md`, `SECURITY.md`, `DECISIONS.md`, `ARCHITECTURE.md`, `PROJECT_PLAN.md` (Phase 13), `TODO.md`, `REFERENCE_AUDIT.md`. Douyin Source is **required**; not `BLOCKED` for difficulty alone.
- **Code:** No Douyin acquisition implementation yet (policy + architecture only this step)
- **Next step:** Implement `core/douyin_source/` modular pipeline + first strategy (yt-dlp candidate)

---

## 2026-08-27 (Session wrap)

- **Phase:** Close-out — Polish/UI done earlier; Phase 11+12 landed this session end
- **Reality check:** Phases **0–12** in repo; sample dub `output/download_dub_vi.mp4`; Desktop **VI Dub** shortcut; UI template `webui_static/index.html`
- **Tests:** last full run **115 passed**
- **Open (optional only):** user listen-check; UI URL field; CUDA Whisper
- **Next session:** start from `AGENTS.md` + `docs/TODO.md` / `PROGRESS.md` (not chat)

---

## 2026-08-27 (Phase 11 URL + Phase 12 batch)

- **Phase:** 11 + 12
- **What changed:**
  - `DirectUrlSource` / `resolve_to_local_video()` — direct HTTP(S) media only; blocks Douyin/TikTok/YouTube/… watch hosts (no scrape/anti-bot)
  - `core/batch.py` + CLI `--batch` / `--batch-dir` / `--stop-on-error`; `temp/batches/<id>/summary.json`
- **Files changed:** `core/downloader.py`, `core/batch.py`, `app.py`, `tests/test_url_source.py`, `tests/test_batch.py`, docs
- **Tests run:** `python -m pytest` → **115 passed**
- **Result:** Roadmap Phases 0–12 complete under free + local-first constraints
- **Next step:** Optional UI URL field; user listen-check

---

## 2026-08-26 (UI visual refresh + Desktop shortcut)

- **Phase:** Local UI polish
- **What changed:** Redesigned UI (`webui_static/index.html` — Syne/IBM Plex, citrus/ink theme, motion); favicon/assets; `scripts/launch_webui.ps1` + Desktop shortcut **VI Dub.lnk**
- **Tests run:** `tests/test_webui.py` → **5 passed**
- **Result:** Double-click Desktop icon opens http://127.0.0.1:8765
- **Next step:** User open shortcut / visual check

---

## 2026-08-26 (Re-render download_dub_vi + MT cascade)

- **Phase:** Quality / sample refresh
- **What changed:** Fixed `auto` MT so Google probe-success still falls back **per cue** to MyMemory (`CascadeTranslator`). Re-rendered `output/download_dub_vi.mp4` from `input/download.mp4` (Whisper medium CPU, Edge NamMinh, Demucs keep-music, loudnorm).
- **Tests run:** translator + pipeline → **18 passed**; full e2e render exit 0 (~13 min)
- **Result:** `output/download_dub_vi.mp4` (~45.6 MB), job `20260826_163011_download`
- **Next step:** User listen/read-check

---

## 2026-08-26 (Polish + UI review-gate)

- **Phase:** Quality polish + local UI UX
- **What changed:**
  - UI defaults: Whisper **medium**, audio radio (subs / keep-music default / replace / duck), advanced model/device, free-network copy
  - Progress bar + Vietnamese stage labels; in-page `<video>` preview + download
  - **Review gate:** pipeline `pause_for_review` → `waiting_review`; `GET /api/jobs/{id}/transcript`, `POST /api/jobs/{id}/continue`; editable VI cues
  - MT: default `TRANSLATE_BACKEND=auto` (Google→MyMemory→Argos); stronger glossary/polish
  - TTS: backlog-based tempo up to `TTS_MAX_TEMPO_BACKLOG=1.35`; Edge skip+silence on hard fail
  - Mix: light `loudnorm` after amix; bed/TTS volume tweaks
- **Files changed:** `webui.py`, `core/pipeline.py`, `core/translator*.py`, `core/tts.py`, `core/mixer.py`, `config.py`, tests, docs
- **Tests run:** `python -m pytest` → **107 passed**
- **Result:** Plan “Polish and UI” implemented; CLI still runs end-to-end without pause (default)
- **Next step:** Manual UI smoke (short video, edit 1–2 lines); Phase 11/12 still open

---

## 2026-08-26 (Sub/voice sync)

- **Phase:** Dub quality
- **What changed:** When dubbing, ASS timings follow actual TTS speech (`DubTrackResult.timed_segments`); pipeline regenerates subs after TTS. Re-rendered `output/download_dub_vi.mp4`
- **Tests run:** tts/pipeline/subtitle → **35 passed**
- **Result:** On-screen text should appear with the spoken line instead of old ZH slots
- **Next step:** User listen-check

---

## 2026-08-26 (Session wrap — product policy lock)

- **Phase:** Docs / agent memory
- **What changed:** Locked product priorities: **output quality first**, **free only**, **offline not required**. Updated `AGENTS.md`, `.cursor/rules/00-core.mdc`, `.cursor/rules/02-security.mdc`, `PROJECT_PLAN.md`, `DECISIONS.md`, `SECURITY.md`, `TODO.md`.
- **Defaults unchanged in code:** Edge `vi-VN-NamMinhNeural` TTS; MyMemory MT; Whisper medium; Demucs keep-music dub → sample `output/download_dub_vi.mp4`
- **Result:** Future agents must not re-prioritize offline purity over free quality.
- **Next step:** Phase 11 URL source / Phase 12 batch; continue quality polish only if user asks

---

## 2026-08-26 (MT quality: MyMemory + polish)

- **Phase:** Translation quality
- **What changed:** Default `TRANSLATE_BACKEND=mymemory` (free network); Google optional/fallback; Argos offline; glossary polish for names; per-cue translate; re-translated + re-rendered `output/download_dub_vi.mp4`
- **Tests run:** `tests/test_translator.py` → **10 passed**
- **Result:** Dialogue VI much more readable than Argos (Tổng Lục / Tô Nhuyễn Nhuyễn / normal lines)
- **Next step:** Phase 11 URL / Phase 12 batch

---

## 2026-08-26 (Default Edge TTS NamMinhNeural)

- **Phase:** TTS default change (user request)
- **What changed:** `TTS_BACKEND=edge` default; voice `vi-VN-NamMinhNeural`; `edge-tts` dep; SECURITY/DECISIONS updated; re-rendered `output/download_dub_vi.mp4`
- **Tests run:** pytest TTS-related + full suite as available
- **Result:** Free male neural VI dub via Microsoft Edge endpoints (needs network)
- **Next step:** Phase 11 URL / Phase 12 batch

---

## 2026-08-26 (Session wrap)

- **Phase:** Docs + cleanup (end of quality-iteration session)
- **What changed:** Deleted scratch under `temp/` (smoke WAV/PS1, old TTS/mix intermediates, debug job dirs). Kept sample intermediates: `download_audio.wav`, `download_instrumental.wav`, `download_transcript.json`, `download.ass` / `.srt`. Updated `TODO` / `AGENTS` / `PROJECT_PLAN` / `ARCHITECTURE` to match Piper+Demucs+medium ASR reality. Confirmed Windows VI language pack installed; OneCore voice **An** present but **not** visible to classic System.Speech without elevated SAPI registry copy.
- **Tests run:** `python -m pytest` → **101 passed**
- **Result:** MVP Phases 0–10 remain complete; quality upgrades (keep-music, Piper medium, natural TTS pace, Whisper medium) verified in code + sample `output/download_dub_vi.mp4`
- **Known issues:** Argos MT still weak on names/idioms; Windows An needs admin SAPI link; CUDA Whisper may fall back to CPU if cuBLAS missing
- **Next step:** Phase 11 URL source / Phase 12 batch; optional register An + listen-check

---

## 2026-08-26 (Subtitle accuracy: medium ASR + chunk translate)

- **Phase:** Sub quality fix
- **What changed:** Whisper `medium` + beam/prompt; chunk Argos translation; ASS long-cue split; name glossary; re-rendered `output/download_dub_vi.mp4`
- **Tests run:** translator/subtitle/transcriber → **37 passed**
- **Result:** Chinese transcript much cleaner (31 cues vs 70 noisy); VI subs fuller; Argos still imperfect on names/idioms
- **Next step:** User listen/read check; optional manual glossary for this series

---

## 2026-08-26 (TTS intelligibility: medium Piper + natural pace)

- **Phase:** Dub quality fix
- **What changed:** Prefer Piper `vi_VN-vais1000-medium` (22.05 kHz); timeline keeps natural rate, spills into gaps, caps `atempo` at 1.2 (no hard truncate); quieter music bed (`0.45`); re-rendered `output/download_dub_vi.mp4`
- **Files changed:** `core/tts.py`, `config.py`, tests, `docs/DECISIONS.md`, `docs/SECURITY.md`
- **Tests run:** `tests/test_tts.py` `tests/test_mixer.py` → **16 passed**
- **Result:** Full subtitle text spoken; less scratchy/chipmunk; dense lines may drift slightly vs on-screen timing
- **Next step:** User listen check; optional Phase 11 URL source

---

## 2026-08-26 (Piper TTS + clearer dub)

- **Phase:** TTS quality + mix fix
- **What changed:** Piper `vi_VN-25hours_single-low` under `models/piper/`; `--dub` replaces original audio by default; quieter duck (`0.04`) via `--duck-original`; re-rendered `output/download_dub_vi.mp4`
- **Tests run:** tts/mixer/webui → **19 passed**
- **Result:** Neural VI voice + no original speech competing by default
- **Next step:** Phase 11 URL source / user feedback on Piper quality

---

## 2026-08-26 (Phase 10 UI + README)

- **Phase:** 10 + README expand; attempted OS Vietnamese TTS install
- **What changed:** `webui.py` (127.0.0.1 only); README e2e; System.Speech prefers `vi-*` voice when present; tests for UI
- **Files changed:** `webui.py`, `tests/test_webui.py`, `README.md`, `core/tts.py`, docs
- **Tests run:** `python -m pytest` → **92 passed**
- **Result:** Local UI ready. `Install-Language vi-VN` started elevated — may still wait on UAC; voices still EN-only until pack finishes
- **Next step:** Phase 11 URL source / confirm VI voice after user approves UAC

---

## 2026-08-26 (dub render smoke)

- **Phase:** 6–7 live smoke
- **What changed:** Fixed FFmpeg adelay graph (`;` separators); Windows default TTS → System.Speech batch (pyttsx3 hung on multi-utterance). Rendered `output/download_dub_vi.mp4` from existing transcript.
- **Tests run:** `tests/test_tts.py` passed after fix
- **Result:** Dub MP4 written (~45 MB). Machine has English SAPI voices only → VI text spoken with EN voice.
- **Next step:** Install Vietnamese Windows voice for usable dub quality; README expand / Phase 10 UI

---

## 2026-08-26 (pipeline + Phase 9 + lockfile)

- **Phase:** job orchestration + CLI polish + pinned lock
- **What changed:**
  - `core/pipeline.py`: `temp/jobs/<job_id>/`, `status.json`, `run_pipeline`
  - CLI: `--output`, `--job-id`, `--verbose`, `--version`; delegates to pipeline
  - `requirements.lock` pinned from working install
- **Files changed:** `core/pipeline.py`, `app.py`, `config.py`, `core/errors.py`, tests, `requirements.lock`, docs
- **Tests run:** `python -m pytest` → **88 passed**
- **Result:** Filesystem jobs + polished CLI verified with mocks; live e2e still needs Whisper/Argos/(optional) TTS voices
- **Next step:** Expand README / Phase 10 FastAPI UI

---

## 2026-08-26 (Phase 6–7 TTS + dub)

- **Phase:** 6–7 — local Vietnamese TTS + audio mix/dub
- **What changed:**
  - Decision: **pyttsx3 / Windows SAPI** (offline); duck original under TTS by default
  - `core/tts.py`: per-segment synth, `atempo` fit, timeline assemble
  - `core/mixer.py` + `render_subtitle(..., mix_with_original=True)`
  - CLI `--dub` / `--replace-audio`; config `TTS_*`, `DUB_*`
- **Files changed:** `core/tts.py`, `core/mixer.py`, `core/renderer.py`, `core/ffmpeg_utils.py`, `core/errors.py`, `app.py`, `config.py`, `requirements.txt`, tests, docs
- **Tests run:** `python -m pytest` → **81 passed** (incl. `test_tts`, `test_mixer`, renderer integration)
- **Result:** Code + unit tests for TTS/mix path. Live `--dub` needs `pip install pyttsx3` and a Vietnamese SAPI voice when possible.
- **Known issues:** Default Windows install may lack VI voice → falls back to system voice with a warning
- **Next step:** `core/pipeline.py` job JSON / Phase 9 CLI polish

---

## 2026-08-26 (session close)

- **Phase:** 8 polish + first real e2e
- **What changed:**
  - End-to-end on `input/download.mp4` → `output/download_vi.mp4` (Whisper `tiny` + Argos zh→en→vi packs installed)
  - Larger VI font (default 42); bottom **boxblur** cover for burned-in Chinese subs (not transparent black); bar height tuned to `COVER_BAR_HEIGHT_RATIO=0.11`
  - Helper scripts: `scripts/make_demo_output.py`, `scripts/rerender_download.py`
- **Files changed:** `config.py`, `core/renderer.py`, `tests/test_renderer.py`, scripts, docs
- **Tests run:** renderer tests passing after blur filter fix
- **Result:** Subtitled Vietnamese MP4 path works on this machine for `download.mp4`. TTS/dub still not implemented.
- **Known issues:** Close video player before re-render if Windows locks `download_vi.mp4`
- **Next step:** Phase 6 local TTS → Phase 7 mix/dub

---

## 2026-08-26 (Phase 8 render)

- **Phase:** 8 — final MP4 with burned ASS (subtitle-only path; TTS later)
- **What changed:** `render_subtitle` via FFmpeg (`ass=filename='...'` for Windows), H.264 + CRF, audio copy by default, optional dub input. CLI `[6/6]` writes `output/{stem}_vi.mp4`.
- **Files changed:** `core/renderer.py`, `tests/test_renderer.py`, `app.py`, docs
- **Tests run:** full `pytest` → **66 passed** (incl. real FFmpeg burn-in integration)
- **Result:** Subtitled MP4 path implemented. Full CLI e2e still needs working Whisper + Argos packs on a compatible Python.
- **Next step:** Phase 6 local TTS (then Phase 7 mix)

---

## 2026-08-25 (Phase 5)

- **Phase:** 5 — Vietnamese subtitle generation
- **What changed:** ASS + optional SRT; timestamp formatters; ASS escaping; 1–2 line wrap; style from config (`SUBTITLE_*`, alignment). CLI `[5/6]`.
- **Files changed:** `core/subtitle.py`, `tests/test_subtitle.py`, `config.py` (`SUBTITLE_ALIGNMENT`), `app.py`, docs
- **Tests run:** full suite → **55 passed**
- **Result:** Phase 5 verified. Still no final burned MP4 (Phase 8) / TTS (Phase 6).
- **Next step:** Decide TTS engine or implement Phase 8 burn-in for subtitle-only MP4

---

## 2026-08-25 (Phase 4)

- **Phase:** 4 — local zh→vi translation
- **What changed:** `BaseTranslator` / `ArgosTranslator` / `translate_segments` with per-job string cache; direct pair or en pivot; clear errors if package/lang pack missing (no online API). CLI `[4/6]`. `argostranslate` pip-installed on this machine.
- **Files changed:** `core/translator.py`, `tests/test_translator.py`, `app.py`, docs
- **Tests run:** `pytest` input+audio+transcriber+translator → **42 passed**
- **Result:** Phase 4 code verified with mocks. Language packs may still need offline install for live translate.
- **Known issues:** Without Argos zh→vi (or zh→en+en→vi) packs, CLI step 4 raises clear `TranslationError`
- **Next step:** Phase 5 `core/subtitle.py`

---

## 2026-08-25 (Phase 3)

- **Phase:** 3 — local Whisper transcription
- **What changed:** Added `TranscriptSegment`, `WhisperModelHolder` (load once, CUDA→CPU fallback), `transcribe_audio`, JSON serialize helpers. CLI step `[3/6]` + `--device`. Mocked unit tests. Installed `faster-whisper` via pip (import currently blocked on this host by App Control on PyAV DLL).
- **Files changed:** `core/transcriber.py`, `tests/test_transcriber.py`, `app.py`, docs (`ARCHITECTURE`, `PROJECT_PLAN`, `TODO`, `PROGRESS`, `AGENTS`, `README`)
- **Tests run:** `python -m pytest tests/test_transcriber.py tests/test_input.py tests/test_audio.py -v` → **34 passed**
- **Result:** Phase 3 code + tests verified. Real model inference not smoke-tested on Python 3.14 here (DLL policy).
- **Known issues:** `import faster_whisper` fails with PyAV `DLL load failed ... Application Control policy` on this machine — clear `TranscriptionError` guides user; prefer Python 3.11/3.12 venv for live ASR.
- **Next step:** Phase 4 local translator (`core/translator.py`)

---

## 2026-08-25 (Phase 1 verify + Phase 2)

- **Phase:** 1 verified; 2 implemented
- **What changed:** Re-ran Phase 1 tests and FFmpeg check. Implemented `core/audio.py` (`extract_audio` mono PCM WAV 16 kHz). Added `tests/test_audio.py`. CLI now runs steps [1/6] validate + [2/6] extract. Logging to `logs/app.log`.
- **Files changed:** `core/audio.py` (new), `tests/test_audio.py` (new), `app.py`, `docs/ARCHITECTURE.md`, `docs/TODO.md`, `docs/PROGRESS.md`, `docs/PROJECT_PLAN.md`, `AGENTS.md`, `README.md`
- **Tests run:** `python -m pytest tests/test_input.py tests/test_audio.py -v` → **21 passed**; CLI smoke with 1s synthetic MP4 → WAV written
- **Result:** Phases 1–2 verified. No transcription yet.
- **Known issues:** CLI deletes existing `{stem}_audio.wav` in `temp/` before re-extract for same stem (intentional for reruns)
- **Next step:** Phase 3 `core/transcriber.py` (faster-whisper)

---

## 2026-08-25 (session close)

- **Phase:** 0 close-out
- **What changed:** Session end housekeeping — refreshed project memory status; removed disposable leftovers; no new pipeline code.
- **Files changed:**
  - Updated: `AGENTS.md`, `docs/TODO.md`, `docs/PROJECT_PLAN.md`, `docs/PROGRESS.md`, `README.md`
  - Deleted: `input/test.mp4` (8-byte fake fixture from earlier CLI checks)
  - Deleted (local caches): `.pytest_cache/`, `__pycache__/` trees
- **Tests run:** None in this close-out step
- **Result:** Phase 0 documented as complete. Phase 1 stub remains pending re-verify. Ready for next session → pytest then Phase 2 `core/audio.py`
- **Known issues:** Full MVP pipeline still unimplemented; reference repo must not be cloned/run
- **Next step:** See `docs/TODO.md` → NOW

---

## 2026-08-25 (reference audit)

- **Phase:** 0 — security baseline / reference policy
- **What changed:** Static-only audit of remote `Caoboi1/douyin-vi-pipeline` (no clone, no execute). Documented per-file SAFE TO STUDY vs DO NOT ADOPT. Updated security/decisions memory.
- **Files changed:** `docs/REFERENCE_AUDIT.md` (created); `docs/SECURITY.md`, `docs/DECISIONS.md`, `docs/PROGRESS.md`, `docs/TODO.md`, `AGENTS.md` (updated)
- **Tests run:** None (documentation / remote static read only)
- **Result:** Policy locked: study safe files only; do not run reference repo
- **Known issues:** Reference uses Gemini + edge-tts + yt-dlp — incompatible with our local-first MVP defaults
- **Next step:** Continue Phase 1 verify → Phase 2 audio; when implementing later stages, reimplement ideas from SAFE TO STUDY files only

---

## 2026-08-25

- **Phase:** 0 — project context setup
- **Status:** IN PROGRESS → documentation delivered in this session
- **What changed:** Created persistent agent memory (`AGENTS.md`, `docs/*`, `.cursor/rules/*`). Did **not** implement new pipeline stages in this task.
- **Files changed (this task):**
  - Created: `AGENTS.md`
  - Created: `docs/PROJECT_PLAN.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, `docs/PROGRESS.md`, `docs/TODO.md`, `docs/SECURITY.md`
  - Created: `.cursor/rules/00-core.mdc`, `01-architecture.mdc`, `02-security.mdc`, `03-workflow.mdc`, `04-python.mdc`
- **Tests run:** None (documentation-only task; no code changes)
- **Result:** Project memory established. Existing Phase 1 stub code left untouched.
- **Known issues / prior reality (from earlier work, not re-verified in this task):**
  - Repo already contains Phase 1-oriented code: `app.py` CLI validation stub, `config.py`, `core/downloader.py` (`LocalFileSource`, `validate_video_input`), `core/ffmpeg_utils.py`, `core/errors.py`, `tests/test_input.py`, `requirements.txt`, `README.md`
  - Full ASR → translate → TTS → dub → render pipeline is **not** implemented
  - `requirements.txt` lists future packages (unpinned); installing them was out of scope for this docs task
- **Next step:** Continue Phase 1 verification / polish if needed, then Phase 2 audio extraction (`core/audio.py`) per `PROJECT_PLAN.md` and `TODO.md`

---

## Prior work note (pre-docs session)

Earlier engineering produced local input validation and tests. That work is **inventory**, not a claim that Phases 2–12 are done. Re-verify with tests before marking Phase 1 fully complete in TODO.
