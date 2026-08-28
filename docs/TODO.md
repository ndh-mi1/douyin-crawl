# TODO

Keep tasks granular. Never mark complete without verification recorded in `PROGRESS.md`.

## NOW

- [ ] User xem `output/nhanh_fast_sach.mp4` — preset Nhanh sau khi gỡ rò ngữ cảnh MT, sub không còn lặp câu trước
- [ ] User listen-check `output/xin_quality.mp4` (clip 71 s, preset Xịn, mix đè đã vá)
- [ ] Chạy lại preset Xịn để xem MT sạch + Gemini cho kết quả tốt tới đâu (bản Xịn hiện tại dịch trên MT còn rò ngữ cảnh)
- [ ] **Song song hoá Edge TTS** — nút thắt số 1 theo benchmark: 8–15 s/câu, tuần tự, chiếm 27–65% thời gian job. `asyncio.Semaphore(4)` trong `_run_all`, giữ nhỏ để tránh rate limit
- [ ] Bật `h264_nvenc` khi có GPU — render tốn 3 ph 46 cho clip 71 s với blur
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
- [ ] Chạy song song 2–3 job (hiện tuần tự: 5 kênh × 3 clip ≈ 2,5 giờ)
- [ ] Auto upload Facebook Reels — cần page access token dài hạn + App Review; **chưa bắt đầu**
- [ ] Ngân sách Gemini: 1 request/clip ngắn, 2/clip dài → 90–180 req/ngày, free tier Flash 250 req/ngày và 10 req/phút. Không phải nút thắt nhưng cần đếm và dừng mềm khi chạm trần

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
