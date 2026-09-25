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

## Policy note (2026-08-26 / updated 2026-08-27)

- **Allowed by default:** free network calls that improve quality (Edge TTS, MyMemory/Google via deep-translator, model downloads).
- **Required product network path:** Douyin ingestion (channel/video discovery + media acquisition) — see below.
- **Not required:** fully offline operation.
- **Still forbidden:** paid API keys as MVP requirement for MT/TTS; credential harvesting; commercial CAPTCHA-solving SaaS; DRM circumvention of unrelated media; stealing others’ sessions.
- Every new network dependency must be listed in the table below.

## Douyin ingestion (mandatory)

- Product requires a modular **Douyin Source** that can resolve account/channel/video URLs into validated local media for the existing pipeline.
- Strategies (e.g. **yt-dlp**, HTTP clients) are pluggable; pipeline still sees only local paths.
- Document chosen strategy, endpoints, and failure modes in `DECISIONS.md`.
- Rate-limit and fail clearly when Douyin blocks the client; do not pretend success.
- **Do not** treat Douyin ingestion as `BLOCKED` only because it is hard or previously discouraged in older policy text.

### Channel listing runs a real browser (2026-08-29)

yt-dlp no longer has a Douyin *user page* extractor, and plain HTTP to a profile
returns the captcha interstitial, so `strategies/browser.py` drives Chromium
(Playwright) to list a channel. Rules for that path:

- The browser loads **the user's own** Douyin session: cookies they exported to
  `temp/douyin_cookies.txt`, plus a persistent profile at
  `temp/douyin_browser` (both gitignored working dirs, never committed).
- The page issues its own signed listing request; we only read the JSON response.
  We do **not** reimplement or forge Douyin's `a_bogus` signature.
- **No captcha-solving service.** When Douyin challenges, we open a visible
  window and wait (`DOUYIN_BROWSER_LOGIN_WAIT_S`, default 240 s) for the person
  at the keyboard to clear it; if they do not, we fail with a clear message.
- Nothing is uploaded and no other site is visited: the browser opens only the
  channel URL the user configured.
- Set `DOUYIN_LIST_STRATEGY=ytdlp` to disable the browser path entirely.

## External network dependencies

| Dependency | Possible network | Required? |
|------------|------------------|-----------|
| faster-whisper models | Model download on first use | For ASR unless models pre-placed |
| Argos language packs | Pack download/setup | Offline MT when `TRANSLATE_BACKEND=argos` |
| **deep-translator (MyMemory/Google)** | HTTPS to free MT endpoints per cue | **Default translation** (`TRANSLATE_BACKEND=auto`) |
| Direct URL `VideoSource` | HTTPS GET of direct media | Optional helper (`DirectUrlSource`) |
| **Douyin Source** (`YtDlpStrategy`) | Douyin / CDN via **yt-dlp**; optional cookies file or `--cookies-from-browser` | **Mandatory product path** (video download) |
| **Douyin channel listing** (`strategies/browser.py`) | Chromium (Playwright) opens the configured channel URL with the user's cookies; reads the page's own `aweme/post` JSON | **Mandatory** — yt-dlp has no user-page extractor |
| Playwright Chromium | ~200 MB one-time download via `python -m playwright install chromium` | Needed for channel listing |

| demucs | First-time model weight download | Keep-music dub |
| piper-tts voice ONNX | Manual/one-time HF download | Optional offline TTS |
| **edge-tts** | Microsoft Edge neural TTS | **Default TTS** |
| **Google Gemini API** | `generativelanguage.googleapis.com` — polish VI translations after MT | Optional; user `GEMINI_API_KEY`; Phase 15 feed |
| **Groq / OpenRouter API** | `api.groq.com` / `openrouter.ai` — backup polish cascade | Optional; server/client env vars |
| **PayOS API** | `api-merchant.payos.vn` — tạo link thanh toán VietQR & webhook HMAC | Phase 17 PayOS Credit (`PAYOS_*` envs) |

Any new network call needs an explicit reason in code review + update here.

### Client Key & Data Isolation Policy (Windows App)

- **Client Gemini Key:** Khách dùng Windows App tự lưu `GEMINI_API_KEY` trong file `temp/local_secrets.env` trên máy khách. Mã nguồn App tuyệt đối **không** gửi API key hoặc cookie Douyin của khách về server của chủ tool.
- **PayOS Secrets:** Các biến `PAYOS_CLIENT_ID`, `PAYOS_API_KEY`, `PAYOS_CHECKSUM_KEY` chỉ được lưu trong biến môi trường server (hoặc `temp/local_secrets.env` trên server). Webhook PayOS bắt buộc kiểm tra chữ ký HMAC-SHA256 trước khi cộng credit.


---

## Local web UI

- `python webui.py` binds **127.0.0.1:8765** only (localhost). Non-local bind hosts are refused.
- Upload size capped (~500 MiB). Job ids sanitized. No auth (local desktop assumption).

---

## Subprocess usage

- Allowed for FFmpeg (and similarly justified tools) with **argument lists**
- Douyin strategies may invoke reviewed CLIs (e.g. yt-dlp) via argv lists + timeouts
- Default `shell=False`
- Capture and surface errors; timeout where appropriate
- Do not interpolate unsanitized user strings into shell command lines

Current: FFmpeg/ffprobe via argument lists in `ffmpeg_utils`, `audio`, `renderer`, `tts`, `mixer`, `separator`. pyttsx3 / System.Speech are local. **edge-tts** uses HTTPS to Microsoft endpoints (no API key; see network table).

---

## Downloaded files

- User / Douyin videos: process locally; do not re-upload unless a future feature explicitly opts in
- Models: store under documented cache/`models/`; treat as large untrusted blobs until checksum/source is trusted
- Never download → execute arbitrary scripts/binaries as part of the app

---

## Access-control / abuse (forbidden vs allowed)

**Forbidden:**

- Credential harvesting; commercial CAPTCHA-solving services
- DRM circumvention of unrelated commercial media
- Using another person’s session without their control

**Allowed (product):**

- Douyin channel/video discovery and media acquisition for this tool, under modular strategies, with clear errors on platform blocks
- User-supplied cookies/tokens **only via env vars** if a strategy requires them (never commit): `DOUYIN_COOKIES_FILE`, `DOUYIN_COOKIES_FROM_BROWSER`, local `temp/douyin_cookies.txt` (gitignored), or cloud secrets **`DOUYIN_COOKIES_B64` / `DOUYIN_COOKIES_CONTENT`** (bootstrapped at webui startup into `temp/douyin_cookies.txt`; never log cookie values)

---

## Dependency risks

- `requirements.txt` currently uses lower-bound (`>=`) pins — supply-chain risk on install
- Minimize dependencies; justify each addition in `DECISIONS.md`
- Re-audit after adding network-capable libraries

---

## Prior static audit note

A static audit of the Phase 1 tree found no malware/backdoor patterns in-repo source (subprocess limited to FFmpeg version check; no exfiltration). That is **not** a proof of perpetual safety. Re-audit when phases add network, TTS, or downloaders.
