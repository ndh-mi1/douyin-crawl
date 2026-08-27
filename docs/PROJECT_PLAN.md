# PROJECT PLAN

Roadmap for the Vietnamese video translation and dubbing pipeline.

**Rule:** Do not mark a phase completed unless the work exists in the repo and has been verified (tests and/or manual check recorded in `PROGRESS.md`).

## Product priorities

1. **Output quality (“xịn”)** over offline purity.
2. **Free** backends only for the default path (no paid API keys).
3. **Network OK** when free and it improves MT/TTS quality.
4. **Douyin ingestion is mandatory** (modular Source); local file input remains supported.
5. No Docker/DB for MVP; no credential harvesting; no commercial CAPTCHA SaaS.

## MVP definition

```text
local video
  → Chinese ASR (faster-whisper)
  → Chinese → Vietnamese translation (MyMemory default; Argos offline fallback)
  → Vietnamese TTS (edge-tts NamMinhNeural default)
  → Vietnamese subtitles
  → final MP4 (FFmpeg; optional Demucs keep-music dub)
```

Local file input is mandatory and must work without any URL downloader.

---

## Phase 0 — Project setup and security baseline

**Goal:** Persistent agent/docs context, security posture documented, repo inspectable.

**Deliverables:**
- `AGENTS.md`, `docs/*`, `.cursor/rules/*`
- Threat model and subprocess/dependency rules in `SECURITY.md`
- Clear inventory of what already exists vs planned

**Status:** COMPLETE (2026-08-25) — `AGENTS.md`, `docs/*` (incl. `REFERENCE_AUDIT.md`, `SECURITY.md`), `.cursor/rules/*`. Application pipeline still incomplete; see `PROGRESS.md`.

---

## Phase 1 — Local video input

**Goal:** Accept and validate local video files independently of any downloader.

**Requirements:**
- Supported: `.mp4`, `.mov`, `.mkv`, `.webm`
- Validate existence, extension, readability
- Detect FFmpeg availability with clear errors
- `VideoSource` abstraction; `LocalFileSource` first
- Typed errors (`VideoInputError`, `FFmpegError`, …)

**Status:** COMPLETE (2026-08-25) — validation + CLI + tests re-verified (`tests/test_input.py` 12 passed; FFmpeg on PATH).

---

## Phase 2 — FFmpeg audio extraction

**Goal:** `extract_audio(video_path, output_path)` → mono PCM WAV, 16 kHz.

**Requirements:**
- `subprocess` with argument list (`shell=False`)
- Fail clearly on non-zero FFmpeg exit
- Create output dirs; do not silently overwrite unrelated files
- Log command safely

**Status:** COMPLETE (2026-08-25) — `core/audio.py` + `tests/test_audio.py` (incl. real FFmpeg integration). CLI step `[2/6]`.

## Phase 3 — Local Whisper transcription

**Goal:** Chinese speech → timed segments via faster-whisper.

**Status:** COMPLETE (2026-08-25) — `core/transcriber.py` + mocked tests. CLI step `[3/6]`. Requires `pip install faster-whisper` for real runs (unit tests mock the model).

---

## Phase 4 — Chinese → Vietnamese translation

**Goal:** Translate **segment-by-segment** (never one giant string). Local backend preferred (e.g. Argos).

**Status:** COMPLETE (2026-08-25) — `core/translator.py` + mocked tests. CLI step `[4/6]`. Requires `pip install argostranslate` and offline zh→vi (or zh→en + en→vi) packages; never falls back to online APIs.

---

## Phase 5 — Vietnamese subtitle generation

**Status:** COMPLETE (2026-08-25) — `core/subtitle.py` + tests. CLI step `[5/6]` writes ASS + SRT under `temp/`.

---

## Phase 6 — Vietnamese TTS

**Status:** COMPLETE (2026-08-26) — `core/tts.py`. Default **edge-tts** `vi-VN-NamMinhNeural` (free, network). Offline: Piper / eSpeak / System.Speech / pyttsx3. Natural-pace timeline (mild `atempo` ≤ 1.2). CLI: `--dub`.

**Constraints:** Default TTS uses free Microsoft Edge neural (network). Offline backends available via `TTS_BACKEND`. Cloud paid APIs still not required.

---

## Phase 7 — Audio mixing / dubbing

**Status:** COMPLETE (2026-08-26) — Default `--dub` **keeps music** via Demucs (`core/separator.py`) then mixes TTS (`MUSIC_BED_VOLUME`). Flags: `--replace-audio`, `--duck-original`. `core/mixer.py` + renderer mux.

---

## Phase 8 — Final video rendering

**Status:** COMPLETE (2026-08-26) — `core/renderer.py` burns ASS to H.264 MP4; stream-copies audio by default; optional dub track / duck-mix. CLI → `output/{stem}_vi.mp4`.

---

## Phase 9 — CLI

**Status:** COMPLETE (2026-08-26) — `app.py` uses `run_pipeline`; `--help` examples; `--output` / `--job-id` / `--verbose` / `--version` / `--dub`.

---

## Phase 10 — Local web UI

**Status:** COMPLETE (2026-08-26) — `webui.py` FastAPI + single HTML page on `127.0.0.1:8765`; upload, model/device, optional dub, poll `status.json`, download output.

---

## Phase 11 — Optional URL input / download source

**Goal:** Optional `VideoSource` for direct HTTP(S) media URLs (helper).

**Status:** COMPLETE (2026-08-27) — `DirectUrlSource` + `resolve_to_local_video()`. Generic direct media only. **Douyin watch/channel URLs are handled by Phase 13 (Douyin Source), not by refusing them forever.**

---

## Phase 12 — Batch processing

**Goal:** Process multiple local files with isolated job dirs and simple status JSON (no DB).

**Status:** COMPLETE (2026-08-27) — `core/batch.py` + CLI `--batch` / `--batch-dir`.

---

## Phase 13 — Douyin Source (mandatory)

**Goal:** Given a Douyin account/channel/video URL, discover and acquire videos into local files, then feed the existing pipeline.

**Flow:**

```text
Douyin Source → Channel/Account discovery → Video discovery
  → Video metadata → Media acquisition → Validation → Pipeline
```

**Constraints:** Modular strategies; pipeline stays strategy-agnostic; document ToS/rate-limit risks; fail clearly on platform blocks. Do not mark this phase `BLOCKED` only because implementation is incomplete.

**Status:** COMPLETE (2026-08-27) — `core/douyin_source/` + yt-dlp strategy; CLI/UI wired. Live Douyin e2e verified with cookies file (see `PROGRESS.md`).

---

## Phase 14 — UI polish + output quality (“xịn”)

**Goal:** Optimize local Web UI (aesthetics + UX) and pipeline output quality (subs, MT, TTS, mix) without paid APIs.

**Plan:** `docs/PHASE14_PLAN.md` (workstreams A–G, sub-phases 14.1–14.4, acceptance criteria).

**Status:** COMPLETE (2026-08-27) — see `PROGRESS.md` Phase 14 entries. Manual listen-check optional.

---

## Explicit non-goals (MVP)

- Docker, Redis, Celery, database
- Paid cloud APIs as required path for MT/TTS
- Replacing Douyin Source with manual-upload-only as the product
- Over-engineered distributed architecture
