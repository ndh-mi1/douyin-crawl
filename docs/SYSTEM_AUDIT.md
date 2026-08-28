# SYSTEM AUDIT — douyin (PC.Setup VI)

**Audit date:** 2026-08-28  
**Scope:** Full repository static analysis + `python -m pytest -q` (151 passed, 23 warnings).  
**No application code modified.**

---

## 1. Executive summary

The project is a **modular local pipeline** with a **FastAPI Web UI**, **Douyin ingestion via yt-dlp**, and **free-network-first** MT/TTS defaults. Core e2e path is **implemented and tested** (151 unit/integration tests with mocks). Production reliability depends heavily on **Douyin cookies**, **optional Gemini API**, **Demucs on Windows**, and **Edge TTS network**.

**Highest risks:** downloader fragility, no mid-pipeline resume, Gemini hard-fail, sequential feed blocking on review/Demucs, missing `config.LOG_FILE` for CLI.

---

## 2. Dependency audit

| Dependency | Version constraint | Used by | Required/Optional | Risk / notes |
|------------|-------------------|---------|-------------------|--------------|
| faster-whisper | >=1.0.0 | `core/transcriber.py` | Required for ASR | Large model download; GPU optional |
| argostranslate | >=1.9.0 | `core/translator.py` | Optional (fallback MT) | Heavy language packs |
| deep-translator | >=1.11.0 | `core/translator.py` | Default MT path | Network; rate limits |
| edge-tts | >=6.1.0 | `core/tts.py` | Default TTS | Network to Microsoft |
| yt-dlp | >=2024.8.0 | `core/douyin_source` | Required for Douyin | Unpinned upper bound; platform drift |
| pyttsx3 | >=2.90 | `core/tts.py` | Optional TTS | Windows SAPI fallback |
| piper-tts | >=1.2.0 | `core/tts.py` | Optional TTS | Local ONNX in `models/piper/` |
| demucs | >=4.0.0 | `core/separator.py` | Optional (keep-music) | Large weights; Windows App Control issues |
| fastapi | >=0.110.0 | `webui.py` | UI only | — |
| uvicorn | >=0.27.0 | `webui.py` | UI only | — |
| python-multipart | >=0.0.9 | `webui.py` | Upload forms | — |
| pytest | >=8.0.0 | tests | Dev | — |

**Notes:**

- `requirements.txt` uses **minimum versions**, not pins (except `requirements.lock` for reproducibility).
- No `requests`/`httpx` in requirements — HTTP via `urllib`, `yt-dlp`, `edge-tts`, `deep-translator`.
- Duplicate TTS surface (edge, piper, espeak, pyttsx3, system_speech) — intentional fallback chain.
- Demucs + faster-whisper + yt-dlp = **large** install; conflicts with “minimal local” if all enabled.

---

## 3. Security audit (static)

### Network endpoints (expected)

| Endpoint / service | Module | Classification |
|--------------------|--------|----------------|
| `generativelanguage.googleapis.com` | `translator_gemini.py` | MEDIUM — user transcript text sent if Gemini enabled |
| Google / MyMemory (via deep-translator) | `translator.py` | MEDIUM — cue text for MT |
| Microsoft Edge TTS | `edge-tts` | MEDIUM — Vietnamese text for speech |
| Douyin / CDN (yt-dlp, direct URL) | `ytdlp.py`, `downloader.py` | MEDIUM — user-initiated download |
| Short-link expand | `resolver.py` | LOW — HEAD/GET to Douyin short URLs |

No telemetry, analytics, or hidden upload channels found in `core/` or `webui.py`.

### Process execution

| Pattern | Finding | Severity |
|---------|---------|----------|
| `subprocess.run` with argv lists | FFmpeg, yt-dlp, Demucs, espeak, PowerShell TTS batch | INFO — expected |
| `shell=True` | **Not used** in Python code | INFO |
| Dynamic `eval/exec` | **Not found** in `core/`, `webui.py`, `app.py` | INFO |
| Base64 obfuscation | **Not found** | INFO |

**Scripts:** `scripts/*.ps1` launch local `python webui.py`; `export_douyin_cookies.ps1` reads browser cookie DB (user-operated). `install_desktop_shortcut.ps1` creates shortcut.

### Files & secrets

| Item | Location | Severity |
|------|----------|----------|
| Douyin cookies | `temp/douyin_cookies.txt` (gitignored via `temp/**`) | MEDIUM — user must protect file |
| Gemini API key | env / `temp/local_secrets.env` | MEDIUM — not logged in code paths reviewed |
| Job artifacts | `temp/jobs/`, `output/` | LOW — local only |
| Recursive delete | No bulk delete in core pipeline | INFO |

### Web UI exposure

- Binds **127.0.0.1** only (local).
- No authentication on API routes — acceptable for local MVP; **MEDIUM** if port forwarded.

### Security findings summary

| Severity | Count | Examples |
|----------|-------|----------|
| CRITICAL | 0 | — |
| HIGH | 0 | No credential harvesting observed |
| MEDIUM | 4 | Cloud MT/TTS/Gemini; cookies file; unauthenticated local API |
| LOW | 2 | Short-link HTTP; launcher scripts |
| INFO | Many | FFmpeg/yt-dlp subprocess |

---

## 4. External reference repository

**Reference:** `Caoboi1/douyin-vi-pipeline` — documented in `docs/REFERENCE_AUDIT.md`.

| Question | Finding |
|----------|---------|
| Cloned into repo? | **No** |
| Code copied wholesale? | **No** — independent modules (`core/douyin_source/`, pipeline structure) |
| Ideas adapted? | **Yes** — stage order, SRT timing concepts, Douyin via yt-dlp (reimplemented) |
| Tight coupling? | **No** — reference not a dependency |

Project policy: static study only; Gemini in reference vs our optional Gemini polish is a **product choice**, not copy-paste.

---

## 5. Test coverage

**Command:** `python -m pytest -q`  
**Result:** **151 passed**, 23 warnings (FastAPI `on_event` deprecation, httpx/TestClient).

| Test file | Focus |
|-----------|-------|
| `test_pipeline.py` | Pipeline stages, review, gemini disabled in fixtures |
| `test_webui.py` | API routes, mocked pipeline |
| `test_douyin_source.py` | Resolver, yt-dlp mocks |
| `test_channel_feed.py` | Feed config/state, pick cursor |
| `test_tts.py` | Segment scheduling, backends mocked |
| `test_translator.py` | MT backends mocked |
| `test_gemini_polish.py` | Gemini polish mocked |
| `test_audio_mix.py` | Filter graph strings |
| `test_renderer.py` | FFmpeg argv mocked |
| `test_system_health.py` | Health probes |
| Others | audio, subtitle, batch, mixer, separator, input, url_source |

### Not covered (gaps)

- Live Douyin download (network)
- Live Gemini / Edge TTS / MyMemory
- Live Demucs on CI
- Full UI browser E2E
- Feed scheduler long-running behavior
- CLI `app.py` with real `_setup_logging` (`LOG_FILE` missing in config)
- Resume after crash mid-ASR/TTS

---

## 6. Performance bottlenecks (code-structure analysis)

| Bottleneck | Why |
|------------|-----|
| Whisper ASR | CPU/GPU bound; `medium` default |
| Demucs separation | Per-job GPU/CPU; model download |
| Sequential feed | `run_channel_feed` — one video at a time |
| Edge TTS | Network + per-segment synthesis |
| Gemini polish | Network; chunk size 24 lines |
| FFmpeg render | Encode + ASS burn; single-threaded per job |
| Repeated work | Re-run pipeline re-does ASR/MT if job failed late |
| Whisper model holder | Singleton — good; first load slow |

No GPU batching across jobs. No parallel feed workers.

---

## 7. State / resume / idempotency weaknesses

| Topic | Behavior |
|-------|----------|
| Status values | `pending`, `running`, `waiting_review`, `done`, `error` |
| Persistence | JSON in `temp/jobs/<id>/` |
| Resume | **Only** `continue_pipeline` after `waiting_review` |
| Stage cache | Artifacts on disk (wav, transcript) but **no** auto-resume from them on error |
| Failed TTS | Must re-run job (re-ASR unless transcript exists and manual hack) |
| Duplicate videos | `was_ingested()` in `douyin_state.json`; UI «Tải lại» bypasses |
| Stale `running` | Possible if Web UI killed mid-job — library shows «treo» |

---

## 8. UI audit (verified)

See `docs/CURRENT_STATE.md` §5.

**Automated Channel (①):** config + catalog + daily run; banner guides setup; polls `GET /api/feed`.

**Dịch & xem (②):** split view; `watchJob` polls; preview in right panel; library actions: Xem / Duyệt / Theo dõi.

**Gaps:** no job cancel; feed progress not granular during long Demucs; F5 loses client poll until user clicks Theo dõi/Xem.

---

## 9. Top 10 technical risks

1. **Douyin / yt-dlp breakage** — cookies expire, API changes, NOTE URLs rejected.
2. **Gemini hard-fail** — enabled polish aborts job at 46% (user-reported `gemini-2.0-flash` 404; default now `gemini-3.6-flash`).
3. **No mid-pipeline resume** — wasted ASR/MT on late failures.
4. **Demucs unavailable** — keep-music degrades to duck; quality/consistency varies.
5. **Edge TTS network** — silent segments on failure; dub timing gaps.
6. **Feed + pause_for_review** — automation stops until manual continue.
7. **Catalog window only** — not full channel back-catalog sync.
8. **`config.LOG_FILE` missing** — CLI logging may crash (`app.py` line 36).
9. **Unauthenticated local API** — risky if exposed beyond localhost.
10. **Sequential daily feed** — slow for 4× long videos with Demucs + Gemini.

---

## 10. Recommended next steps (do not implement here)

Priority order:

1. **Fix `config.LOG_FILE`** (e.g. `LOGS_DIR / "app.log"`) — CLI reliability.
2. **Gemini resilience** — graceful skip or retry on 404/rate limit; model list env doc.
3. **Resume from artifacts** — if `transcript.json` exists and stage failed after MT, skip ASR/MT.
4. **Feed progress API** — expose running job stage to UI during sequential feed.
5. **Job cancel endpoint** — stop background pipeline thread safely.
6. **Catalog pagination** — optional deeper channel history (bounded).
7. **Demucs probe + UI** — clear «Duck mode» when keep-music unavailable.
8. **Listen-check fixtures** — golden audio regression (manual + doc).
9. **Pin critical deps** in CI (`requirements.lock`).
10. **FastAPI lifespan** — replace deprecated `on_event("startup")`.

---

## 11. Audit methodology

- Read all `core/*.py`, `webui.py`, `app.py`, `config.py`, UI HTML/JS.
- Grep: subprocess, urllib, shell=True, eval, secrets paths.
- Review `docs/REFERENCE_AUDIT.md`, `docs/SECURITY.md`, tests.
- Ran `pytest` without modifying source.
- Did **not** execute yt-dlp, Gemini, or downloaders against live Douyin.

---

## 12. Document cross-reference

| Document | Role |
|----------|------|
| `docs/CURRENT_STATE.md` | Architecture, flows, feature table |
| `docs/ARCHITECTURE.md` | Stage contracts (some labels still say «planned» for Douyin — code is ahead of doc) |
| `docs/SECURITY.md` | Policy |
| `docs/DECISIONS.md` | Design decisions |
| `docs/PROGRESS.md` | Changelog |
| `AGENTS.md` | Agent entry point |
