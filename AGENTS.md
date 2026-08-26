# AGENTS.md — Project entry point for Cursor agents

## PROJECT NAME

**douyin** (Vietnamese video translation & dubbing)

## PROJECT PURPOSE

Build a Windows tool that takes a user-owned / authorized **local** video and produces a **high-quality** Vietnamese-subtitled and dubbed MP4.

MVP path:

```text
local video → Chinese ASR → Vietnamese translation → Vietnamese TTS → Vietnamese subtitles → final MP4
```

### Product priorities (source of truth)

1. **Output must be “xịn”** — natural VI speech, accurate subs, keep BGM when dubbing.
2. **Free only** — no paid API keys as the normal path.
3. **Offline not required** — free network backends (Edge TTS NamMinh, MyMemory, …) are default when better.
4. Still: local file input; no Docker/DB; no CAPTCHA/DRM/anti-bot bypass.

Primary stack (current defaults): Python 3.11+, FFmpeg, faster-whisper, **MyMemory** MT, **edge-tts** `vi-VN-NamMinhNeural`, Demucs keep-music, modular pipeline.

## CURRENT STATUS

| Item | Reality |
|------|---------|
| Phase | **0–10 done** (CLI + local web UI). |
| Working e2e | CLI subtitle/dub; UI: `python webui.py` → http://127.0.0.1:8765 |
| Existing code | `core/pipeline.py`, `webui.py`; Whisper medium; MyMemory MT; Edge NamMinh TTS; Demucs keep-music; ASS burn-in |
| Quality defaults | `--dub` = Demucs + Edge `vi-VN-NamMinhNeural`; `TRANSLATE_BACKEND=mymemory`; `WHISPER_MODEL=medium` |
| Not implemented | URL source (Phase 11), batch (Phase 12) |
| Docs truth | `docs/` + `.cursor/rules/`. |

Do **not** invent completed features. Do **not** mark phases done without verification.

## WHERE TO READ FIRST

1. `AGENTS.md` (this file)
2. `docs/PROJECT_PLAN.md`
3. `docs/PROGRESS.md`
4. `docs/ARCHITECTURE.md`
5. `docs/DECISIONS.md`
6. `docs/TODO.md`
7. `docs/SECURITY.md`
8. Relevant `.cursor/rules/*.mdc`
9. `docs/REFERENCE_AUDIT.md` before using any external/reference repo ideas

Then inspect existing code under `app.py`, `config.py`, `core/`, `tests/` before editing.

### Reference repo (`Caoboi1/douyin-vi-pipeline`)

- **Static study only** — do not clone, install, or run it.
- Only learn from files marked **SAFE TO STUDY** in `docs/REFERENCE_AUDIT.md`.
- Reimplement independently; never paste whole files from that repo.

## PERMANENT BEHAVIOR RULES

- Inspect before editing; preserve useful existing code; do not delete unrelated files.
- Plan before large changes; prefer the smallest safe change.
- Test after change; never pretend tests passed if they were not run.
- After meaningful work: update `docs/PROGRESS.md` and `docs/TODO.md`.
- On architecture changes: update `docs/ARCHITECTURE.md` and `docs/DECISIONS.md`.
- On security / network-policy changes: update `docs/SECURITY.md`.
- Never invent completed work or fake success messages.
- Never blindly copy external repositories; implement independently unless a dependency is explicitly reviewed and adopted.
- Optimize for **free + high output quality**; offline backends are fallbacks, not the goal.
- Do not bypass auth, CAPTCHA, DRM, or anti-bot controls.
- Do not run as Administrator; do not harvest credentials; keep secrets in env vars only when needed.

## QUICK MAP

| Path | Role |
|------|------|
| `app.py` | CLI entry |
| `webui.py` | Local FastAPI UI (127.0.0.1) |
| `config.py` | Env-overridable settings |
| `core/` | Pipeline modules |
| `tests/` | Unit tests |
| `input/` `output/` `temp/` `logs/` `models/` | Working dirs |
| `docs/` | Persistent project memory |
| `.cursor/rules/` | Always-on agent constraints |
