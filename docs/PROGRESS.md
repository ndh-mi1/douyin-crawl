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

**Status:** IN PROGRESS (2026-08-27) — Phase 15 channel feed + Gemini + multi-page UI.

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

## 2026-08-28 (UI — Dịch & xem gộp)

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
