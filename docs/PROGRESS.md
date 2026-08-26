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
