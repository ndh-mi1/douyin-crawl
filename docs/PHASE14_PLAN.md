# Phase 14 — UI (thẩm mỹ + chức năng) & chất lượng output

**Mục tiêu tối thượng phiên mới:** UI đẹp, dễ dùng, ít lỗi vận hành; output MP4 **đọc/nghe “xịn”** (phụ đề + lồng tiếng).

**Ràng buộc (không đổi):** free backends; Douyin ingestion bắt buộc; không DB; không paid API; pipeline vẫn strategy-agnostic.

**Baseline (2026-08-27):** UI 3 cột `#577590` / `#FFD8BE`; review-gate; Douyin e2e OK với `temp/douyin_cookies.txt`; Demucs fail → duck auto; glossary nhỏ trong `config.py`.

---

## 1. Hiện trạng & gap

### 1.1 UI

| Đã có | Thiếu / yếu |
|--------|-------------|
| 3 cột: nhập / chạy / thư viện | Không hiện trạng cookies / health trực quan |
| Extract URL từ paste Douyin | Không preset chất lượng (user phải mở “Nâng cao”) |
| Poll job + review + preview MP4 | Review: list dài, không jump theo thời gian, không highlight lỗi MT |
| Thư viện + nút Xem sync cột 2 | Job `running` stale sau restart webui |
| `detailMessage` tiếng Việt | Ingest nhiều video kênh → UI chỉ theo 1 `primary_job_id` rõ ràng |
| Responsive 1 cột &lt; 980px | Mobile: chưa có flow “bước” (stepper), cột 2 dễ mất context |

### 1.2 Output (pipeline)

| Stage | Default hiện tại | Gap chất lượng |
|-------|------------------|----------------|
| ASR | `medium`, beam 5, VAD on | Douyin drama / BGM nặng: ASR lệch → MT/TTS theo lệch |
| MT | `auto` Google→MyMemory + mask glossary | Glossary cố định nhỏ; không context cue trước; leak tiếng Trung |
| Sub | ASS Arial 42, cover blur ZH sub | Font/ margin chưa tối ưu 9:16; không preview style trong UI |
| TTS | Edge NamMinh, tempo ≤1.2–1.35 | Chưa preset “rõ hơn / chậm hơn”; duck khi Demucs fail user không chọn chủ động |
| Mix | Demucs keep-music hoặc duck fallback | True keep-music thường fail trên Windows App Control |

---

## 2. Nguyên tắc thiết kế

1. **Một nút “Chuẩn xịn”** — preset map tới model ASR + audio mode + (sau này) MT/TTS tuning; “Nâng cao” cho power user.
2. **Phản hồi rõ ràng** — mọi blocker (cookies, NOTE, dedupe, Demucs) = chip/trạng thái + hành động (tick Tải lại, chọn Duck, mở hướng dẫn).
3. **Review là điểm chất lượng** — user sửa MT trước TTS; UI phải giúp sửa nhanh (highlight, phát đoạn, tìm cue).
4. **Output đo được** — checklist nghe/đọc sau mỗi sub-phase; ghi `PROGRESS.md`.
5. **Smallest safe increment** — mỗi sub-phase ship + test; không refactor UI lớn một lần.

---

## 3. Workstreams

### A — Thẩm mỹ UI (visual polish)

| ID | Việc | Chi tiết | Effort |
|----|------|----------|--------|
| A1 | Design tokens | Chuẩn hóa spacing, shadow, focus ring; giảm inline style | S |
| A2 | Stage timeline | Thanh tiến trình + 6–8 bước có icon (validate→ASR→MT→review→TTS→render) | M |
| A3 | Empty / loading states | Cột 2 & 3: illustration text khi chưa job; skeleton khi poll | S |
| A4 | Mobile stepper | &lt;768px: tab “Nhập → Chạy → Thư viện” thay 3 cột đồng thời | M |
| A5 | Brand polish | Wordmark, pill health, footer gọn; giảm `code` trong hint chính | S |
| A6 | Review typography | Cue card: ZH muted, VI textarea lớn hơn; sticky actions | S |

**Không làm MVP Phase 14:** dark mode, React migration, i18n EN.

### B — Chức năng UI

| ID | Việc | API / file | Effort |
|----|------|------------|--------|
| B1 | **Health bar** | `GET /api/health` → cookies path, ffmpeg, demucs hint | S |
| B2 | **Preset chất lượng** | `Nhanh` (small/cpu/subs), `Chuẩn` (medium/keep_music), `Xịn` (medium/large + duck nếu demucs bad), `Chỉ sub` | M |
| B3 | **localStorage** | Nhớ preset, audio mode, limit | S |
| B4 | Stale `running` | Library: nếu PID không còn / lock mất → badge “Treo — xem lại” | M |
| B5 | Multi-job ingest | Sau ingest kênh: list job IDs + theo dõi từng job hoặc queue tuần tự | M |
| B6 | Review: highlight MT | Heuristic: còn ký tự CJK trong `translation` → viền đỏ | S |
| B7 | Review: tìm / lọc cue | Input filter theo ZH/VI text | S |
| B8 | Review: phát đoạn (optional) | Nếu có `source video` trong job: `<video>` + seek `seg.start` | L |
| B9 | Retry / đổi mode | Lỗi Demucs: nút “Chạy lại với Duck” (new job same input) | M |
| B10 | Glossary UI (phase sau) | Form thêm term → `temp/glossary_user.json` merge MT | L |

### C — Chất lượng dịch (MT)

| ID | Việc | File | Effort |
|----|------|------|--------|
| C1 | Mở rộng glossary | `config.TRANSLATE_GLOSSARY_DEFAULT` + doc hướng dẫn user | S |
| C2 | Context 1 cue | `translate_segments`: prepend shortened prev VI/ZH vào prompt chunk (Google/MyMemory safe length) | M |
| C3 | Polish rules | `polish_translation`: dấu câu Việt, trim, fix “..” , capitalize sau dấu chấm | S |
| C4 | Leak detector | Flag segment nếu CJK còn sau polish → UI B6 | S |
| C5 | Series profile | `temp/series_profile.json` optional: cast names bulk import | M |

### D — Chất lượng ASR

| ID | Việc | Effort |
|----|------|--------|
| D1 | Preset “Xịn” → `medium` hoặc `large` (UI + env) | S |
| D2 | `WHISPER_INITIAL_PROMPT` Douyin drama (config + preset) | S |
| D3 | Beam / VAD tune cho clip có nhạc (doc + optional env) | M |

### E — Chất lượng phụ đề

| ID | Việc | Effort |
|----|------|--------|
| E1 | Font Việt | `Noto Sans` / `Segoe UI` fallback trong ASS | S |
| E2 | 9:16 layout | `SUBTITLE_MARGIN_V`, font size theo `video height` (renderer/subtitle) | M |
| E3 | Preview style | CSS mock trong review (font, size, 2 dòng) | M |
| E4 | Max chars tune | `MAX_CHARS_PER_LINE` theo aspect ratio | S |

### F — Chất lượng TTS & mix

| ID | Việc | Effort |
|----|------|--------|
| F1 | Health → default Duck | Nếu Demucs/lameenc fail probe: UI gợi ý Duck, preset “Xịn” dùng duck | M |
| F2 | Edge clarity preset | `TTS_EDGE_RATE` nhẹ `-5%` trong preset Xịn (config) | S |
| F3 | Mix slider (UI) | `MUSIC_BED_VOLUME` / `DUB_TTS_VOLUME` advanced (Form → webui job) | M |
| F4 | Post-listen tuning | Sau user listen-check: chỉnh tempo cap / bed volume theo feedback | S |

### G — Kiểm thử & acceptance

| ID | Việc |
|----|------|
| G1 | `pytest` — health fields, preset form parsing, glossary context, stale job |
| G2 | Manual matrix — 1 clip Douyin vertical: subs only / duck / (keep-music nếu Demucs OK) |
| G3 | Checklist “xịn” — sub đọc trọn, không leak ZH, dub không chipmunk, BGM không nuốt lời |
| G4 | Ghi `PROGRESS.md` mỗi sub-phase |

---

## 4. Thứ tự triển khai (đề xuất)

```text
14.1 Quick wins (1–2 ngày)
  B1 Health bar + A5
  B2 B3 Preset + localStorage
  B4 Stale running
  F1 Gợi ý Duck khi Demucs bad
  C1 C3 glossary + polish nhẹ

14.2 Review UX (1–2 ngày)
  A6 B6 B7 highlight + filter
  A2 Stage timeline
  E1 font Việt ASS

14.3 Output depth (2–3 ngày)
  C2 context MT
  D1 D2 ASR preset/prompt
  E2 E4 subtitle 9:16
  F2 F3 TTS/mix tuning

14.4 Polish & optional (khi còn thời gian)
  B5 multi-job ingest UI
  B8 B9 video seek + retry duck
  A4 mobile stepper
  B10 glossary editor
```

---

## 5. Acceptance criteria (Phase 14 DONE)

### UI

- [x] User mới: dán Douyin → thấy cookies OK/NOT OK trước khi chạy
- [x] Preset “Chuẩn” không cần mở Nâng cao
- [x] Review: cue nghi lỗi MT được highlight; có filter
- [x] Thư viện: job treo sau restart không hiện “đang chạy” vô hạn (`stale` badge)
- [x] Mobile: dùng được flow 3 bước (tab/stepper)

### Output

- [x] Cùng 1 clip Douyin: phụ đề VI không còn leak ZH rõ ràng (polish + highlight; review gate)
- [ ] Dub duck: giọng rõ, BGM không che lời (user listen-check — 2 MP4 trong `output\`)
- [x] Video 9:16: sub không tràn mép (`resolve_subtitle_style_for_video`)
- [x] Tests CI xanh (`pytest` 143 passed); manual G2: e2e #2 keep-music done; listen-check pending

---

## 6. Rủi ro & giảm thiểu

| Rủi ro | Giảm thiểu |
|--------|------------|
| Context MT làm API lỗi / chậm | Giới hạn chars; fallback segment-only |
| UI scope creep | Chỉ `index.html` + `webui.py` cho MVP; không SPA framework |
| Demucs vẫn fail | Duck là default “an toàn” trên Windows; keep-music = “thử nếu máy cho” |
| Font ASS không có trên máy | Fallback chain + doc cài Noto |

---

## 7. File dự kiến chạm

| File | Workstream |
|------|------------|
| `webui_static/index.html` | A, B, E3 |
| `webui.py` | B, F3, health |
| `config.py` | C, D, E, F presets |
| `core/translator.py`, `core/translator_glossary.py` | C |
| `core/subtitle.py`, `core/renderer.py` | E |
| `core/tts.py`, `core/mixer.py` | F |
| `tests/test_webui.py`, `tests/test_translator*.py` | G |
| `docs/PROGRESS.md`, `docs/TODO.md`, `docs/PROJECT_PLAN.md` | G |

---

## 8. Không nằm Phase 14

- Paid MT/TTS APIs
- Auto Facebook upload
- CUDA Whisper bắt buộc (optional speed)
- Douyin NOTE support
- Tách `index.html` thành React/Vite
