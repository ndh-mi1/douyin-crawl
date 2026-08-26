# SECURITY

Security baseline for this repository. Update when assumptions change.

## Rule (reference code)

> Reference repositories may be read for architecture and algorithmic understanding, but code must be independently implemented unless a dependency is explicitly reviewed and intentionally adopted.

### Binding rule for `Caoboi1/douyin-vi-pipeline`

Because that repo is **not** trusted at 100%:

- **Static read only** (GitHub web/API/raw). **Do not clone** into this workspace to “try running.”
- **Do not** `pip install -r` from the reference repo.
- **Do not** execute its scripts.
- Only learn from files marked **SAFE TO STUDY** in `docs/REFERENCE_AUDIT.md`.
- Never paste whole reference files into this project.

Additional:

- Static-analysis-first for any external/reference repository
- Never blindly copy external repositories into this tree
- Never execute downloaded reference code
- Never auto-install a reference repo
- Never copy secrets from examples or other machines into the repo
- Never run this tool as Administrator unless there is an exceptional, documented reason (default: **no**)

---

## Threat model (MVP)

| Asset | Risk |
|-------|------|
| User videos / transcripts | Leakage via unexpected network upload |
| Machine integrity | Malicious dependency, PATH-hijacked `ffmpeg`, download+exec |
| Credentials | Accidental logging or embedding of API keys |
| User accounts on platforms | Bypass/scraping tooling |

**In-scope attackers:** malicious deps, accidental unsafe subprocess, future URL downloader misuse, supply-chain typosquats.

**Out of scope for app to “solve”:** already-compromised OS; user intentionally pasting secrets into chat.

---

## Trusted components (when used as intended)

- This repository’s reviewed source under `app.py`, `config.py`, `core/`, `tests/`
- System FFmpeg installed by the user from a known channel (e.g. winget package they chose)
- Explicitly pinned, reviewed PyPI packages once adopted

## Untrusted components

- Arbitrary user-supplied file paths (treat as untrusted input; validate)
- Future URL content and third-party HTML/CDN responses
- Unpinned PyPI upgrades
- Any binary discovered via `PATH` (including a fake `ffmpeg`)
- External “reference” git repos until audited

---

## Policy note (2026-08-26)

- **Allowed by default:** free network calls that improve quality (Edge TTS, MyMemory/Google via deep-translator, model downloads).
- **Not required:** fully offline operation.
- **Still forbidden as MVP requirement:** paid API keys; credential harvesting; anti-bot bypass.
- Every new network dependency must be listed in the table below.

## External network dependencies

**Current application source (Phase 1 stub):** no HTTP client usage observed in project Python code.

**Planned / dependency-driven (document before enabling):**

| Dependency | Possible network | Required? |
|------------|------------------|-----------|
| faster-whisper models | Model download on first use | For ASR unless models pre-placed |
| Argos language packs | Pack download/setup | Offline MT when `TRANSLATE_BACKEND=argos` |
| **deep-translator (MyMemory/Google)** | HTTPS to free MT endpoints per cue | **Default translation** (`TRANSLATE_BACKEND=mymemory`); no API key |
| Optional URL `VideoSource` | Fetch user-authorized public media | Phase 11 only; constrained |
| demucs | First-time model weight download | Local vocal/music separation for keep-music dub |
| piper-tts voice ONNX | Manual/one-time Hugging Face download into `models/piper/` | Optional offline Vietnamese neural TTS |
| **edge-tts** | Microsoft Edge online neural TTS per utterance | **Default TTS** (`vi-VN-NamMinhNeural`); free; needs network at dub time |

Any new network call needs an explicit reason in code review + update here.

---

## Local web UI

- `python webui.py` binds **127.0.0.1:8765** only (localhost). Non-local bind hosts are refused.
- Upload size capped (~500 MiB). Job ids sanitized. No auth (local desktop assumption).

---

## Subprocess usage

- Allowed for FFmpeg (and similarly justified tools) with **argument lists**
- Default `shell=False`
- Capture and surface errors; timeout where appropriate
- Do not interpolate unsanitized user strings into shell command lines

Current: FFmpeg/ffprobe via argument lists in `ffmpeg_utils`, `audio`, `renderer`, `tts`, `mixer`, `separator`. pyttsx3 / System.Speech are local. **edge-tts** uses HTTPS to Microsoft endpoints (no API key; see network table).

---

## Downloaded files

- User videos: process locally; do not upload unless a future feature explicitly opts in
- Models: store under documented cache/`models/`; treat as large untrusted blobs until checksum/source is trusted
- Never download → execute arbitrary scripts/binaries as part of the app

---

## Access-control / platform abuse (forbidden)

- No CAPTCHA solving, DRM circumvention, auth bypass, or anti-bot evasion
- URL input (if added) only for publicly accessible / user-authorized content; fail clearly otherwise

---

## Dependency risks

- `requirements.txt` currently uses lower-bound (`>=`) pins — supply-chain risk on install
- Minimize dependencies; justify each addition in `DECISIONS.md`
- Re-audit after adding network-capable libraries

---

## Prior static audit note

A static audit of the Phase 1 tree found no malware/backdoor patterns in-repo source (subprocess limited to FFmpeg version check; no exfiltration). That is **not** a proof of perpetual safety. Re-audit when phases add network, TTS, or downloaders.
