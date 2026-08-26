# TODO

Keep tasks granular. Never mark complete without verification recorded in `PROGRESS.md`.

## NOW

- [ ] Phase 11: Optional URL `VideoSource`
- [ ] Phase 12: Batch

## NEXT (quality — free network OK)

- [ ] User listen/read-check: `output/download_dub_vi.mp4` (NamMinh + MyMemory + keep-music)
- [ ] Optional: expand `TRANSLATE_GLOSSARY_*` / polish rules for series names
- [ ] Optional: if Google MT works on user’s network, compare vs MyMemory and keep the better free default
- [ ] Optional: CUDA Whisper if cuBLAS stack fixed (speed, not required for quality)

## LATER

- [ ] Optional offline fallback polish (Piper/Argos) — not a product goal
- [ ] Listen-compare Edge NamMinh vs Piper / Windows An (curiosity only)

## DONE

- [x] Phases 0–10 (incl. FastAPI UI `webui.py` on 127.0.0.1)
- [x] Expand README e2e (`--dub`, jobs, lockfile, UI)
- [x] Phases 0–9 (pipeline job JSON + CLI polish + requirements.lock)
- [x] Phases 6–7: mix/dub (keep-music Demucs)
- [x] Real e2e subtitled + dub smoke (`output/download_vi.mp4`, `output/download_dub_vi.mp4`)
- [x] Default TTS: **edge-tts** `vi-VN-NamMinhNeural` (free network)
- [x] Default MT: **MyMemory** + name polish (Argos offline fallback)
- [x] Unlock Windows SAPI **Microsoft An** (elevated OneCore → Speech Tokens copy)
- [x] Product policy locked: **free + quality-first; offline optional** (2026-08-26)

## BLOCKED

- [ ] Cloud API keys / **paid** APIs as MVP requirement
- [ ] Clone/run reference repos / Gemini / yt-dlp Douyin core (anti-bot bypass)
