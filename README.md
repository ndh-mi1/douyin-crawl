# Douyin Translator (local-first)

Local Windows tool that turns an authorized/local video into a Vietnamese-subtitled (and optionally dubbed) MP4.

**Status:** Phases **0–10** — CLI + local web UI. No paid API for the normal path after models/voices are installed.

```powershell
pip install -r requirements.lock
# UI deps (if not in lock yet):
pip install fastapi uvicorn python-multipart

python app.py input\download.mp4
python app.py input\download.mp4 --dub
python webui.py
# open http://127.0.0.1:8765
```

---

## 1. Requirements

- Windows 10/11 (primary)
- Python 3.11+ (3.12 recommended if 3.14 has DLL policy issues)
- FFmpeg on `PATH`
- Disk for Whisper + Argos models
- For good `--dub`: Windows **Vietnamese TTS voice** (Microsoft **An**)

## 2. Python environment

```powershell
python --version
cd D:\project\douyin
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

## 3. FFmpeg

```powershell
winget install Gyan.FFmpeg
ffmpeg -version
```

Open a **new** terminal after install.

## 4. pip install

```powershell
python -m pip install -U pip
pip install -r requirements.lock
pip install fastapi uvicorn python-multipart   # Phase 10 UI
```

Looser installs: `pip install -r requirements.txt`.

## 5. Models / language packs

| Piece | Notes |
|------|--------|
| Whisper | First ASR run downloads model (`WHISPER_MODEL`, default `small`; try `tiny` for speed) |
| Argos | Need zh→vi **or** zh→en + en→vi packs offline |
| TTS | Windows System.Speech; prefers `vi-*` voice when installed |

Install Vietnamese language / TTS (Admin PowerShell):

```powershell
Install-Language -Language vi-VN
```

Then Settings → Time & language → Speech → confirm Vietnamese voice, or Narrator → Add legacy voices.

## 6. CLI end-to-end

```powershell
# Subtitles only → output\download_vi.mp4
python app.py input\download.mp4

# Dub (duck original under VI TTS)
python app.py input\download.mp4 --dub

# Custom output + verbose logs
python app.py input\download.mp4 -o output\custom_vi.mp4 -v --model tiny

# Replace original audio entirely
python app.py input\download.mp4 --dub --replace-audio
```

Each run creates `temp\jobs\<job_id>\` with `status.json`, `audio.wav`, `transcript.json`, `subs.ass` / `.srt`, optional `dub.wav`.

## 7. Local web UI (Phase 10)

```powershell
python webui.py
```

Open **http://127.0.0.1:8765** only (bind refuses non-local hosts). Upload a video, pick model, optional dub, poll status, download result.

## 8. Output layout

```
input/              # source videos
output/             # final *_vi.mp4
temp/jobs/<id>/     # per-job work + status.json
logs/app.log
models/             # optional local models
```

## 9. Troubleshooting

| Problem | Check |
|--------|--------|
| `FFmpeg was not found` | Install; restart terminal; `where.exe ffmpeg` |
| Argos / translation error | Install zh→vi or zh→en+en→vi packs |
| Whisper / PyAV DLL | Prefer Python 3.11–3.12 venv |
| Dub sounds English | Install Vietnamese TTS voice (`Install-Language vi-VN`) |
| Re-render file locked | Close player holding `output\*_vi.mp4` |
| UI not reachable | Must use `127.0.0.1:8765`; check firewall only if you changed bind (don’t) |

## 10. Architecture (short)

`INPUT → AUDIO → ASR → TRANSLATE → SUBTITLE → [TTS → MIX] → RENDER → OUTPUT`

Orchestration: `core/pipeline.py`. CLI: `app.py`. UI: `webui.py`. See `docs/ARCHITECTURE.md`.

## 11. Development progress

| Phase | Scope | Status |
|------|--------|--------|
| 0–9 | Docs → pipeline/CLI/lock | Done |
| 6–7 | TTS + dub | Done |
| 10 | FastAPI UI `127.0.0.1` | Done |
| 11–12 | URL source / batch | Pending |
