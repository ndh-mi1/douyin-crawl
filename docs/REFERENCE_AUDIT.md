# REFERENCE AUDIT — Caoboi1/douyin-vi-pipeline

**Audit mode:** STATIC ONLY (GitHub API + raw file read)  
**Date:** 2026-08-25  
**Actions NOT taken:** clone, `pip install`, execute any script/binary from the reference repo.

Source: https://github.com/Caoboi1/douyin-vi-pipeline (public, `main`, ~0 stars, no license file in tree, language Python).

---

## Policy (binding for this project)

1. **Do not clone** the reference repo into this workspace.
2. **Do not run** its code, installers, or dependencies “to try it.”
3. **Do not copy** whole files into `D:\project\douyin`.
4. Learn **ideas and algorithms** only from files rated **SAFE TO STUDY**.
5. Re-implement independently under our local-first / security rules.
6. There is **no such thing as 100% proven safe** for a third-party repo; ratings below are based on *observed* static source only.

---

## Inventory (remote tree)

| Path | Role (observed) |
|------|-----------------|
| `main.py` | End-to-end pipeline (~863 lines) |
| `utils.py` | SRT timing / video id / ffprobe duration helpers |
| `subtitle_editor.py` | Local Tkinter SRT editor |
| `logo_manager.py` | Local Tkinter logo UI (unrelated to core MVP) |
| `digital_clock.py` | Unrelated multi-timezone clock UI |
| `requirements.txt` | Dep list |
| `.env.example` | Env template (API key placeholder) |
| `README.md` / `CLAUDE.md` | Docs (README partially outdated vs code) |
| `urls.example.txt` | Example Douyin URLs |

No `.exe`, no install hooks, no GitHub Actions observed in root listing.

---

## Risk summary of the reference as a whole

| Concern | Severity | Notes |
|---------|----------|-------|
| Sends transcript text to **Google Gemini** | HIGH *(privacy / not local-first)* | `GOOGLE_API_KEY` + `generate_content` |
| **edge-tts** calls Microsoft online TTS | MEDIUM | Network TTS; conflicts with offline MVP preference |
| **yt-dlp** Douyin URL download | MEDIUM *(ops/ToS)* | **Allowed as reviewed strategy candidate** for mandatory Douyin Source (2026-08-27); still implement in-tree wrappers — do not clone reference repo |
| Unpinned deps + `requests` declared | LOW–MEDIUM | Supply-chain / unused surface |
| New low-traffic repo, no LICENSE file | LOW | Trust / provenance weaker |
| README vs code mismatch (Claude vs Gemini) | INFO | Docs unreliable |
| Classic malware (stealers, reverse shells, obfuscation) | **Not observed** in inspected source | Still not “proven clean forever” |

**Overall reference rating for *our* project:** usable as **architecture study only**. **Not** safe to adopt as a dependency or to run on a main PC.

---

## Per-file verdict

### SAFE TO STUDY (ideas only — reimplement; do not paste wholesale)

| File | Why relatively lower risk | What to learn |
|------|---------------------------|---------------|
| `utils.py` | Pure helpers + local `ffprobe` argv list; no HTTP client in this file | SRT time parse/format; duration via ffprobe JSON |
| `subtitle_editor.py` | Local Tk UI + `pysrt`; no network | Segment edit UX patterns; dataclass for entries |
| High-level **stage order** in `main.py` | Conceptual only | download→extract→ASR→translate→TTS→mix→report *(we replace download/translate/TTS with our choices)* |
| Job folder layout idea | Conceptual | Per-video output dir + report JSON |

### STUDY WITH CAUTION (patterns OK; do not copy behavior)

| File / area | Caution |
|-------------|---------|
| `main.py` FFmpeg argv lists | Useful structure; verify Windows ASS path escaping ourselves; their concat TTS ignores per-segment timeline (quality bug) |
| `main.py` Whisper→SRT loop | Keep timestamps; we use **faster-whisper** + CPU fallback, not necessarily `large-v3` openai-whisper |
| TTS voice config dicts | Idea OK; prefer **local** TTS for MVP |

### DO NOT ADOPT / DO NOT RUN / DO NOT COPY

| File / behavior | Reason |
|-----------------|--------|
| Entire `main.py` as drop-in | Cloud Gemini + yt-dlp + edge-tts + policy conflicts |
| `download_video()` / yt-dlp Douyin path | Study for Phase 13 Douyin Source strategies; reimplement — do not paste |
| Gemini / any cloud MT path | Violates local-first MVP unless explicitly decided later |
| `edge-tts` as required path | Network; document if ever optional |
| `.env.example` / real API keys | Never copy secrets; placeholders only |
| `requirements.txt` as our deps | Different stack (openai-whisper, google-generativeai, yt-dlp, …) |
| `digital_clock.py` | Irrelevant; uses `os.system` for clear/cls |
| `logo_manager.py` | Out of MVP scope; skip unless product later needs logos |

---

## Network destinations implied by reference (do not enable here blindly)

| Component | Destination / effect | Data sent |
|-----------|----------------------|-----------|
| Google Generative AI | Google API | Subtitle/transcript batches + API key |
| edge-tts | Microsoft Edge TTS endpoints | Vietnamese text segments |
| yt-dlp | Douyin / CDNs as resolved by yt-dlp | URL fetch; may involve platform ToS / access issues |
| Whisper first run | Model download (OpenAI/whisper cache) | Model weights |

---

## What our project should take away

- Keep modular stages and timed segments (already in our `ARCHITECTURE.md`).
- Prefer **local file → faster-whisper → local MT → local TTS → FFmpeg**.
- Treat reference repo as **read-only remote study material**, never as executable dependency.
- Re-audit if their `main` branch changes (new commits can add malice later).

---

## Explicit non-claims

- This audit does **not** prove the reference is malware-free for all time.
- Raw.githubusercontent.com content could change after this date; pin a commit SHA if re-auditing.
- Binary behavior of PyPI packages named in their `requirements.txt` was **not** executed or fully audited here.
