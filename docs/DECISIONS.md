# DECISIONS LOG

Format for new entries:

```text
## YYYY-MM-DD — Title
- Decision:
- Reason:
- Consequence:
```

---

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
- **Consequence:** URL download (Phase 11) is optional and constrained; no anti-bot bypass.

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

## 2026-08-26 — Product policy: free + quality-first (offline optional)

- **Decision:** Default stack may use **free network** services. **Do not** require offline. **Do not** require paid APIs. Optimize for **subtitle/dub output quality**.
- **Reason:** User confirmed: “chỉ cần free, không cần offline… quan trọng là output phải thật xịn.”
- **Consequence:** Defaults stay Edge TTS NamMinh + MyMemory MT + Whisper medium + Demucs keep-music. Offline (Piper/Argos/SAPI) remain opt-in fallbacks. Agents must not re-impose “offline-only MVP” as a hard goal. Document new free network endpoints in `SECURITY.md`.

## 2026-08-26 — Default MT: MyMemory (free network) + glossary tokens

- **Decision:** Default `TRANSLATE_BACKEND=mymemory` via `deep-translator` (free, no API key). Fallback chain for `auto`/`google`: Google → MyMemory → Argos. Glossary uses durable tokens `⟦Nn⟧`. Per-cue translate (`TRANSLATE_CHUNK_CHARS=0`) to avoid mis-aligned chunk splits.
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

## 2026-08-26 — Local web UI binds 127.0.0.1 only

- **Decision:** Phase 10 FastAPI UI (`webui.py`) listens only on localhost (`127.0.0.1` / `::1`); refuse other bind hosts.
- **Reason:** Avoid accidental LAN exposure of upload/job API on a desktop tool.
- **Consequence:** Open `http://127.0.0.1:8765`; document in `SECURITY.md` + README.
