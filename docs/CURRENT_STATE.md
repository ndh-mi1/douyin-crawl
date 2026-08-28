# CURRENT STATE — douyin (douyin-crawl)

**Audit date:** 2026-08-28  
**Method:** Static read of repository + `pytest` (151 passed). No application code modified for this document.

---

## 1. What the tool does today

Windows-first **local** tool that takes a **local video**, **direct HTTP media URL**, or **Douyin URL/account**, then:

1. Extracts audio → Chinese ASR (faster-whisper)
2. Translates segments zh→vi (online cascade default; Argos offline fallback)
3. Optionally polishes Vietnamese via **Google Gemini API** (user key)
4. Optionally pauses for **translation review** (Web UI)
5. Generates **segment-level Vietnamese TTS** (Edge `vi-VN-NamMinhNeural` default)
6. Builds ASS/SRT subtitles (timings follow TTS when dubbing)
7. Mixes audio (Demucs keep-music, duck, or replace)
8. Renders **H.264 + AAC MP4** with burned-in Vietnamese ASS

**Product UI branding:** `douyin-crawl` — Douyin Trung → Việt (đổi từ `PC.Setup` ngày 2026-08-29).

**Not implemented:** auto upload to Facebook/TikTok; paid MT/TTS as default; database/Celery/Docker.

---

## 2. Repository inventory (production-relevant)

```text
douyin/
├── app.py                 CLI entry
├── webui.py               FastAPI local UI (127.0.0.1:8765)
├── config.py              Env-overridable settings
├── requirements.txt       MVP deps (mostly unpinned minimum versions)
├── requirements.lock      Pinned snapshot (optional install)
├── core/
│   ├── pipeline.py        Orchestration + job JSON
│   ├── downloader.py      VideoSource (local, direct URL, Douyin dispatch)
│   ├── douyin_source/     Modular Douyin discovery + yt-dlp acquire
│   ├── channel_feed.py    Daily channel feed + catalog cursor
│   ├── audio.py           FFmpeg extract mono 16 kHz WAV
│   ├── transcriber.py     faster-whisper ASR
│   ├── translator.py      MT backends + glossary
│   ├── translator_gemini.py Gemini polish (optional)
│   ├── translator_glossary.py
│   ├── subtitle.py        ASS/SRT generation
│   ├── tts.py             Multi-backend segment TTS + timeline
│   ├── separator.py       Demucs instrumental
│   ├── mixer.py           Bed + dub WAV mix
│   ├── audio_mix.py       Duck/sidechain filter graph
│   ├── renderer.py        FFmpeg burn-in + mux
│   ├── ffmpeg_utils.py    FFmpeg discovery + helpers
│   ├── batch.py           CLI batch runner
│   ├── system_health.py   FFmpeg/cookies/Demucs probes
│   ├── local_secrets.py   GEMINI_API_KEY → temp file
│   └── errors.py          Typed errors
├── webui_static/index.html Single-page UI (inline CSS/JS)
├── scripts/               Launcher, cookies export, icons, rerender helpers
├── tests/                 23 test modules, 151 tests
├── docs/                  Project memory
├── assets/                App icons (png/ico)
├── input/ output/ temp/ logs/ models/  Working dirs (gitignored contents)
└── .cursor/rules/         Agent constraints
```

**Excluded from architecture summary:** `__pycache__`, `.pytest_cache`, `temp/jobs/*` artifacts, `logs/*.log`, git objects.

---

## 3. Actual pipeline architecture

```text
INPUT (path / URL string)
  → resolve_to_local_video()          core/downloader.py
  → [Douyin] ingest_douyin_url()      core/douyin_source/service.py
  → validate_video_input()            core/downloader.py

AUDIO
  → extract_audio()                   core/audio.py  (FFmpeg)

ASR
  → transcribe_audio()                core/transcriber.py  (faster-whisper)
  → TranscriptSegment[]               core/transcriber.py

TRANSLATION
  → translate_segments()              core/translator.py
  → [optional] polish_segments_gemini() core/translator_gemini.py

REVIEW (optional)
  → pause: status=waiting_review      core/pipeline.py
  → continue_pipeline()               core/pipeline.py

TTS (if dub)
  → build_dub_track()                 core/tts.py  (per-segment + timeline)

SEPARATE (if keep_music)
  → separate_instrumental()           core/separator.py  (Demucs)

SUBTITLE
  → generate_subtitles()                core/subtitle.py  (uses TTS timings if dub)

AUDIO MIX
  → mix_dub_audio() OR duck in render   core/mixer.py, core/audio_mix.py

RENDER
  → render_subtitle()                 core/renderer.py  (libx264 + AAC)

OUTPUT
  → output/<stem>_vi.mp4              config.OUTPUT_DIR
  → temp/jobs/<job_id>/status.json
```

**Coupling:** `core/pipeline.py` imports stage modules; stage modules do **not** import Douyin strategies. Douyin is upstream of `run_pipeline(local_path)`.

---

## 4. End-to-end flows (verified call chains)

### A. Local video → MP4

| Step | Call |
|------|------|
| CLI | `app.py` → `run_pipeline(path, dub=…)` |
| Web UI | `POST /api/jobs` → `start_job()` → `run_pipeline()` |
| Pipeline | `validate_video_input` → `extract_audio` → `transcribe_audio` → `translate_segments` → [gemini] → `_finish_from_transcript` or `waiting_review` |
| Finish | `build_dub_track` → `generate_subtitles` → `render_subtitle` |

### B. Single Douyin video URL → MP4

| Step | Call |
|------|------|
| CLI | `resolve_input_sources` → `ingest_douyin_url` → `run_pipeline` |
| Web UI | `POST /api/douyin/ingest` → `ingest_douyin_url` → `run_pipeline` per job |
| Douyin | `YtDlpStrategy.acquire()` in `core/douyin_source/strategies/ytdlp.py` |

### C. Douyin channel → catalog

| Step | Call |
|------|------|
| Feed UI | `POST /api/feed/refresh-catalog` → `refresh_catalog()` |
| Core | `discover_account_catalog()` → `extract_flat_entries()` (yt-dlp `-J`, flat playlist) |
| Persist | `temp/feed_state.json` (`catalog`, `cursor=0`) |

### D. Douyin channel → daily batch

| Step | Call |
|------|------|
| UI / scheduler | `POST /api/feed/run` or `run_channel_feed_if_needed()` on startup |
| Core | `pick_next_metas()` → `acquire_video_meta()` → `run_pipeline()` **sequentially** per video |
| Limit | `daily_limit` (default 4); once per calendar day unless `force` |

### E. Review → continue TTS/render

| Step | Call |
|------|------|
| UI | Poll `GET /api/jobs/{id}` → `waiting_review` → edit cues |
| UI | `POST /api/jobs/{id}/continue` → `continue_pipeline()` |
| Core | Reload `transcript.json` → `_finish_from_transcript()` (TTS → subtitle → render) |

**No resume** for failed jobs mid-pipeline (except review continue).

---

## 5. Web UI (verified from `webui_static/index.html` + `webui.py`)

### Shell

- Brand: **douyin-crawl** — «Douyin Trung → Việt»
- Health chips: FFmpeg, cookies, keep-music (Demucs), Gemini key
- Hash routes under `#/pc-setup/…`

### Tab ① Tự động kênh (`#/pc-setup/daily`)

- Form: channel URL, videos/day, audio mode, auto-run checkbox
- Advanced: Gemini key, gemini toggle, pause-for-review, catalog limit
- Actions: Lưu, Làm mới danh sách, Chạy hôm nay
- Banner + catalog list (bottom-up order in backend)
- APIs: `GET/POST /api/feed/*`, `POST /api/settings/gemini-key`

### Tab ② Dịch & xem (`#/pc-setup/videos`)

**Layout:** left sidebar + right main panel (mobile: Danh sách | Xem tabs)

| Left | Right |
|------|-------|
| Form: Douyin link / file, presets, advanced | Stage timeline, progress bar, status text |
| Library list (24 recent jobs) | Review panel (cues + continue/skip) |
| | Video preview + download link |

- Poll: `GET /api/jobs/{id}` every 1.5s via `watchJob()`
- Library **Xem** → `watchJob()` → `showResult()` → preview in **same tab** (right panel)
- APIs: ingest, jobs, library, glossary, health

### State management

- Client-side only (no Redux): `currentJobId`, `timer`, `localStorage` for preset
- Server state: `temp/jobs/<id>/status.json`

---

## 6. Channel / catalog system

| Topic | Implementation |
|-------|----------------|
| Config storage | `temp/feed_config.json` (`FeedConfig`) |
| State storage | `temp/feed_state.json` (`catalog`, `cursor`, `last_run_date`, errors) |
| Catalog fetch | yt-dlp flat playlist, limit `catalog_limit` (10–200, default 100) |
| Ordering | `discover_account_catalog` reverses list → **oldest in window first** (bottom-up intent) |
| Daily pick | `pick_next_metas`: from `cursor`, skip `was_ingested()`, up to `daily_limit` |
| Dedupe | `temp/douyin_state.json` `ingested_ids` + skip in pick |
| Pagination | **Single window** only — no multi-page crawl of entire channel history |
| Failed video | Logged in `errors`; feed continues; `last_error` on state |
| Retry | Manual re-run; no per-stage retry API |
| Scheduler | `FEED_CHECK_INTERVAL_S` (default 3600) while Web UI process alive |
| `pause_for_review` in feed | Pipeline stops at review — feed does **not** auto-continue that job |

**Full channel sync:** **NOT IMPLEMENTED** — only latest N entries from flat extract, refreshed on demand.

---

## 7. Download / source

| Input | Handler |
|-------|---------|
| Local file | `LocalFileSource` |
| Direct `.mp4` CDN URL | `DirectUrlSource` (rejects platform watch pages) |
| Douyin video/account | `ingest_douyin_url` → `YtDlpStrategy` |
| Cookies | `DOUYIN_COOKIES_FILE` or `temp/douyin_cookies.txt`; optional `DOUYIN_COOKIES_FROM_BROWSER` |
| Library | yt-dlp subprocess (argv list, no `shell=True`) |
| NOTE URLs | Rejected (`reject_if_note`) |
| Force re-download | `douyin_force` / `skip_ingested=False` |

---

## 8. ASR / translation / TTS / mix / subs / render (summary)

| Stage | Key facts |
|-------|-----------|
| ASR | faster-whisper; default `medium`; VAD on; CUDA→CPU fallback; `TranscriptSegment` timestamps preserved in JSON |
| MT | Default `auto`: Google→MyMemory→Argos; per-cue (`TRANSLATE_CHUNK_CHARS=0`); glossary mask for Argos |
| Gemini | Optional; `generativelanguage.googleapis.com`; default model `gemini-3.6-flash`; fails job if enabled and API errors |
| TTS | **Segment-level**: one WAV per cue → `build_dub_track` schedules on timeline (`adelay`+`amix`); not one long naive concat |
| Mix | keep_music: Demucs → `mix_dub_audio`; duck: sidechain in `render_subtitle`; replace: TTS only |
| Subs | ASS + SRT; vertical 9:16 style scaling in `resolve_subtitle_style_for_video`; burned via FFmpeg `ass` filter |
| Render | libx264 CRF 20, AAC 192k/48kHz, keeps source resolution/FPS; optional cover blur on bottom for old subs |

---

## 9. Persistence (no database)

| Data | Location |
|------|----------|
| Job status + artifacts map | `temp/jobs/<job_id>/status.json` |
| Transcript | `temp/jobs/<job_id>/transcript.json` |
| Per-job WAV/ASS/dub | `temp/jobs/<job_id>/` |
| Final MP4 | `output/` |
| Feed config/state | `temp/feed_config.json`, `temp/feed_state.json` |
| Ingest dedupe | `temp/douyin_state.json` |
| Secrets | `temp/local_secrets.env` (gitignored), env vars |
| User glossary | `temp/glossary_user.json` |

---

## 10. Feature status (evidence-based)

| Feature | Status | Evidence |
|---------|--------|----------|
| Local video pipeline | COMPLETE | `run_pipeline`, tests |
| Douyin single video ingest | COMPLETE | `ingest_douyin_url`, yt-dlp tests |
| Douyin account multi-video CLI/UI | COMPLETE | `resolve_input_sources`, ingest API |
| Daily channel feed | PARTIAL | Works sequential; no full history sync; review pause blocks automation |
| Gemini polish | PARTIAL | Implemented; depends on API key + model availability |
| Translation review + continue | COMPLETE | `waiting_review`, `continue_pipeline`, UI |
| Segment TTS timing | COMPLETE | `build_dub_track`, `_schedule_natural_clips` |
| Keep-music (Demucs) | PARTIAL | Works when Demucs runs; duck fallback on failure |
| 9:16 subtitle tuning | COMPLETE | `resolve_subtitle_style_for_video`, tests |
| Web UI PC.Setup | COMPLETE | `webui_static/index.html`, 17 API routes |
| CLI batch | COMPLETE | `core/batch.py`, `app.py --batch` |
| Job cancel | NOT IMPLEMENTED | No API |
| Mid-pipeline resume after error | NOT IMPLEMENTED | Only review continue |
| Full channel sync | NOT IMPLEMENTED | Catalog window only |
| Auto social upload | NOT IMPLEMENTED | — |

---

## 11. Known limitations

1. Douyin ingestion fragile (cookies, yt-dlp, platform changes).
2. Gemini step fails entire job when enabled and API returns error.
3. No retry of individual stages (re-run whole pipeline).
4. Feed `pause_for_review` leaves jobs needing manual continue.
5. Demucs may fail on locked-down Windows → duck fallback.
6. Edge TTS requires network; failure → silent placeholder segments.
7. `config.LOG_FILE` referenced in `app.py` but **not defined** in `config.py` (CLI logging setup may error — untested in pytest).
8. Web UI process must stay open for feed scheduler.

---

## 12. How to produce one output (operator)

**Automated channel (tab ①):** link kênh → Lưu → Làm mới danh sách → Chạy hôm nay → MP4 in `output/`, view tab ②.

**Manual (tab ②):** paste Douyin link or file → preset → Bắt đầu dịch → [duyệt nếu cần] → xem/Tải video bên phải.

**CLI:** `python app.py <path-or-url> --dub`
