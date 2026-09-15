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

---
---

# REFERENCE AUDIT — rin11234/tool-reup-video-trungquoc

**Audit mode:** STATIC ONLY (GitHub contents API + raw file read over HTTPS)
**Date:** 2026-08-30
**Actions NOT taken:** clone, `pip install`, execute any script, read the committed `.env` value.

Source: https://github.com/rin11234/tool-reup-video-trungquoc (public, branch `main`, Python, console menu tool).

**Status: NO CLONE / NO RUN.** Same binding policy as the section above.

---

## Inventory (remote tree, read 2026-08-30)

| Path | Role (observed) |
|------|-----------------|
| `main.py` | Whole tool: menu, yt-dlp download, MoviePy edit, Whisper, googletrans, several TTS backends, upload menu (~1031 lines read) |
| `app.py` | Tiny Streamlit page that only tests Coqui XTTS-v2 reading an SRT |
| `make_thumbnail.py` | OpenCV frame grab → PIL thumbnail 1280×720 with white half-overlay + wrapped title + pasted subscribe PNG |
| `create_subscribe_button.py` | Draws a red "SUBSCRIBE" PNG with PIL |
| `requirements.txt` | UTF-16 file, ~90 hard-pinned deps |
| `README.md` | Vietnamese usage guide; menu 1–6; mentions OpenAI key file |
| `.env` | **Committed** (179 bytes). Value deliberately not read/copied. |
| `.gitignore` | Present but evidently does not cover `.env` |
| `tittle/` | Asset dir for the subscribe button |

All six requested raw URLs on branch `main` were readable; no 404, no `master` fallback needed.

---

## What it actually does (observed in `main.py`)

| Question | Finding |
|----------|---------|
| Download | `yt_dlp.YoutubeDL` with `format='mp4'`, `noplaylist=True`, hard-coded `cookiefile: 'cookies.txt'`. **Single video URLs only** — no channel/account listing, no keyword search, no feed, no scheduler. TikTok "no-watermark" is attempted via a bogus `crop=iw-0:ih-0:0:0` filter plus an invalid `extractor_args` value; it does nothing. |
| ASR | `openai-whisper` `small`, CPU/GPU via torch. Runs detection, then **re-transcribes the whole file** under `zh`, `zh-tw`, `yue` and keeps whichever returns the most segments. |
| Translation | `googletrans==4.0.0rc1` (unofficial, needs the `httpcore` downgrade the README documents), **one cue at a time**, 3 retries, falls back to the original Chinese on failure. Menu also advertises ChatGPT SRT translation with `openai==0.28`; that path is not in the file read. |
| TTS | Menu of gTTS (female), Edge TTS `vi-VN-NamMinhNeural` / `vi-VN-HoaiMyNeural`, Coqui XTTS-v2 (marked broken by the author), and **FPT.AI (paid, API key typed at the prompt)**. |
| Dub timing | **No timing alignment.** `srt_to_voice*` strips the SRT down to plain text, concatenates every line into one string, and synthesizes a single MP3. Sync is then faked by `vfx.speedx` on the *whole video* to match voice length (`sync_video_to_voice`, and the same logic inside `process_video`). Timestamps are discarded. |
| Original-sub cover / watermark | **None.** No blur box, no delogo, no mask. Chinese burned-in subtitles stay visible. |
| Anti-copyright edits | Console menu of MoviePy effects: brightness up/down, contrast, `mirror_x`, blur by downscale-then-upscale, fixed 1-second head/tail trim, percentage crop-zoom, 16:9 or 9:16 forcing. |
| Upload | Menu 4 offers YouTube, Facebook (page access token + page id stored in plain `fb_upload_config.txt`), TikTok ("đang phát triển"), and a `schedule.txt` YouTube batch. Imports `google_auth_oauthlib` / `googleapiclient` (official YouTube API) and `selenium` (browser automation). **`upload_youtube`, `upload_facebook`, `read_schedule_file`, `load_fb_config`, `save_fb_config`, `generate_title_and_desc` are never defined in `main.py`** — menu 4 raises `NameError`, so the upload feature is not demonstrably working in this repo state. |
| Bookkeeping | `processed_log.txt`, one URL per line, linear `in` scan. |

---

## Risk summary

| Concern | Severity | Notes |
|---------|----------|-------|
| **`.env` committed to a public repo** | **HIGH** | Secret material in git history. Not read, not copied. Treat any key in it as burned. Never mirror this practice. |
| Plaintext `fb_upload_config.txt` with page access token | HIGH | Long-lived Page token on disk, unencrypted, next to the code |
| Paid dependency (OpenAI, FPT.AI TTS) | HIGH *(policy)* | Violates our "free only" rule; would be a hard blocker for adoption |
| `selenium` present for upload automation | MEDIUM–HIGH *(ToS)* | Browser-driven posting to platforms is exactly what our rules avoid; use official APIs or manual posting |
| Outdated / broken pins (`googletrans==4.0.0rc1`, `httpcore==0.9.1`, `openai==0.28`) | MEDIUM | RC/abandoned packages, README itself documents the breakage |
| `torch==2.7.1` + `openai-whisper` full stack | MEDIUM | Heavy, and worse than our faster-whisper path |
| Hard-coded absolute ImageMagick path | LOW | `mpyconf.change_settings(r"C:\Program Files\ImageMagick-...")`; breaks on other machines |
| Classic malware (stealer, reverse shell, obfuscation, download-then-exec) | **Not observed** in the files read | Still not "proven clean"; `main.py` was read in full, other files are small |

**Overall rating for *our* project:** **idea study only.** Its pipeline is strictly weaker than ours on quality (no cue-level dubbing, no sub cover, unofficial MT). Value is in the *feature list*, not the implementation.

---

## Per-file verdict

### SAFE TO STUDY (ideas only — reimplement; do not paste)

| File | Why relatively lower risk | What to learn |
|------|---------------------------|---------------|
| `make_thumbnail.py` | Pure OpenCV/PIL, local files, no network | Grab a frame at a chosen time, wrap a title to a width with `font.getlength`, composite an RGBA overlay → a thumbnail/cover generator is cheap for us |
| `create_subscribe_button.py` | PIL only, no network, trivial | Generating a branding PNG once instead of shipping an asset |
| `force_aspect_ratio()` in `main.py` | Conceptual only | Explicit crop-vs-pad decision when forcing 16:9 / 9:16 — we would do it in FFmpeg, not MoviePy |
| Menu-4 `schedule.txt` concept | Conceptual only | A plain text schedule file (path, title, desc, tags, time) is a workable minimal scheduler input format |
| `processed_log.txt` idea | Conceptual only | Already superseded by our per-channel `completed`/`attempts` bookkeeping |

### STUDY WITH CAUTION

| File / area | Caution |
|-------------|---------|
| MoviePy "anti-copyright" effect menu | The *idea* (small colour/mirror/crop perturbation) is cheap in FFmpeg; their blur-by-downscale is destructive, `mirror_x` flips on-screen Chinese text into gibberish, and the blind "Enter = apply everything" branch applies contradictory effects |
| Fixed 1-second head/tail trim | Sometimes useful, but it is a blunt tool and can cut speech |
| Whisper multi-language retry loop | Reasonable instinct, terrible cost (full re-transcribe ×3); we already force `zh` |

### DO NOT ADOPT / DO NOT RUN / DO NOT COPY

| File / behavior | Reason |
|-----------------|--------|
| `.env` (committed) | Secret material; do not read, do not copy, do not imitate |
| `fb_upload_config.txt` pattern | Plaintext long-lived token on disk; ours must stay env-var only |
| `selenium` upload automation | Platform ToS risk; our policy prefers official APIs or manual posting |
| FPT.AI TTS + OpenAI translation | Paid APIs — forbidden as a normal path |
| `srt_to_voice*` concatenate-then-speedx dubbing | Actively worse than our cue-aligned TTS; adopting it would regress output quality |
| `requirements.txt` as our deps | UTF-16, ~90 pins, conflicting/abandoned packages |
| `app.py` Coqui XTTS-v2 path | Author marks it broken; heavy model, no Vietnamese in the XTTS language list shown |
| yt-dlp TikTok "no-watermark" args | Non-functional placeholder, would only mislead |

---

## Network destinations implied (do not enable blindly)

| Component | Destination | Data sent |
|-----------|-------------|-----------|
| yt-dlp | Douyin / TikTok / YouTube + CDNs, with `cookies.txt` | URL fetch; user cookies |
| googletrans | Unofficial Google Translate endpoint | Every cue of the transcript |
| gTTS / edge-tts | Google / Microsoft TTS | Vietnamese text |
| FPT.AI TTS | `api.fpt.ai` | Vietnamese text + **paid** API key |
| OpenAI | `api.openai.com` | Subtitle text + **paid** API key |
| YouTube Data API | Google OAuth + upload | Video file, title, description |
| Facebook Graph | `graph.facebook.com` | Video file + Page access token |

Nothing here changes our own network policy: everything they use that we want, we already have a free equivalent for.

---

## What our project should take away

1. **Cover/thumbnail generation** (`make_thumbnail.py` idea) — cheapest real gap we can close.
2. **A schedule file / queue for publishing** — the format idea is fine even if we never automate the upload itself.
3. **Light frame perturbation + 9:16 normalisation** — we already planned both; their menu confirms it is table stakes for reup tools.
4. **Confirmation that our dubbing is ahead**: cue-aligned TTS, Gemini polish, original-subtitle cover and channel watermark have no counterpart in that repo.

---

## Explicit non-claims

- `main.py` was read in full (1031 lines) on 2026-08-30; the remaining files are small and were read in full. This is **not** a proof of safety for future commits.
- The committed `.env` was **not** opened; we only recorded its existence from the contents API listing.
- The advertised ChatGPT-translation and upload functions were **not** found defined in the code read; the README may describe an older or local-only version.

---
---

# REFERENCE NOTE — "DORO" (tài khoản `muatrangtroi`)

**Audit mode:** NONE POSSIBLE — marketing copy only.
**Date:** 2026-08-30

There is **no public source, no repository, no binary, and no documentation** for this tool. Everything known about it comes from a sales post and its comment thread: download Douyin/YouTube, edit, subtitle, dub, schedule posts to Facebook and Reels, auto-comment and pin an affiliate link; claims of "5k videos, 30 pages, 3 posts/day, go to sleep".

**Verdict: unverifiable marketing.** Do not treat any of it as a proven capability, do not use it to justify a feature, and do not attempt to obtain or run the binary.

Only two of its claimed features are real gaps for us, and their feasibility is bounded by platform rules, not by our effort:

| Claim | Verifiable reality (checked 2026-08-30, Meta docs + developer forum) |
|-------|----------------------------------------------------------------------|
| Schedule Reels to a Page | **Real.** `POST /{page_id}/video_reels` with `upload_phase=START` then `FINISH`, `video_state=SCHEDULED` and `scheduled_publish_time`. Hard limits: duration **3–90 s**, 9:16, ≥540×960, 24–60 fps, **30 API-published reels per rolling 24 h**. Needs a Page access token, `pages_manage_posts` / `publish_video`, an app that has passed **App Review**, and Business Verification for a real Page. |
| Schedule normal Page posts | **Real.** `POST /{page_id}/feed` with `published=false` + `scheduled_publish_time`, between 10 minutes and 30 days ahead. |
| Comment on the Page's own post | **Real.** `POST /{page_post_id}/comments` with `message`, permission `pages_manage_engagement`. |
| **Pin that comment** | **Not available.** Meta's Graph API exposes no pin action for comments; developer-forum threads (2021→2025) report `pinned=true` on a comment id simply does not work. `is_pinned` on a Page *post* is documented but returns `(#100) You do not have sufficient permissions` even with the full page permission set, and is reported still broken years later. **Pinning is a manual UI action.** |
| "5k video / 30 page / auto ngủ" | **Unverified marketing.** Even taken at face value, 30 pages × 3 posts/day = 90 reels/day, which is within the 30-per-page limit only because it is spread across pages; it also implies 30 Page tokens and a reviewed app, or browser automation against Meta's terms. |

**Consequence for our TODO:** scheduling is a legitimate, API-supported feature we could build once the App Review cost is accepted. "Comment + pin affiliate link" can only be **half**-automated (comment yes, pin no) unless someone drives a logged-in browser, which our security rules do not allow us to build.

