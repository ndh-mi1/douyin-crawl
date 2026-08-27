# Douyin Translator (local-first)

Local Windows tool that turns an authorized/local video into a Vietnamese-subtitled (and optionally dubbed) MP4.

**Status:** Phases **0–14** — CLI + web UI + Douyin Source; Phase 14 UI/output polish; 2 Douyin e2e MP4 verified.

```powershell
pip install -r requirements.lock
# UI deps (if not in lock yet):
pip install fastapi uvicorn python-multipart
# Douyin Source:
pip install yt-dlp

python app.py input\download.mp4
python app.py input\download.mp4 --dub
python app.py --batch-dir input\
python app.py https://cdn.example.com/clip.mp4
python app.py https://www.douyin.com/video/7123 --dub
python app.py https://www.douyin.com/user/MS4w... --douyin-limit 4
.\scripts\launch_webui.ps1
# or Desktop shortcut → http://127.0.0.1:8765/#/pc-setup/daily
```

### Douyin cookies (khi yt-dlp báo “Fresh cookies” / “Could not copy Chrome cookie database”)

Edge/Chrome trên Windows thường **không** đọc cookie trực tiếp được. Dùng file:

```powershell
# Đăng nhập Douyin trên Edge → đóng hết Edge → rồi:
powershell -File scripts\export_douyin_cookies.ps1
python webui.py
```

Hoặc extension Edge **Get cookies.txt LOCALLY** → lưu `temp\douyin_cookies.txt`.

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

Open **http://127.0.0.1:8765/#/pc-setup/daily** (tab ① kênh tự động) or **#/pc-setup/videos** (dịch + xem). Bind is local-only.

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
| UI not reachable | Restart via **VI Dub** shortcut; stale server → F5 after shortcut |
| Douyin “Fresh cookies” | Export cookies → `temp\douyin_cookies.txt` (extension on douyin.com) |
| Demucs / lameenc blocked | Auto duck fallback; or pick **Duck** mode; fix Windows App Control for true keep-music |
| Link is `/note/` | Image/text post — use a **/video/** link |
| “Already in state” | Tick **Tải lại** on UI |

## 10. Architecture (short)

`INPUT → AUDIO → ASR → TRANSLATE → SUBTITLE → [TTS → MIX] → RENDER → OUTPUT`

Orchestration: `core/pipeline.py`. CLI: `app.py`. UI: `webui.py`. See `docs/ARCHITECTURE.md`.

## 11. Development progress

| Phase | Scope | Status |
|------|--------|--------|
| 0–9 | Docs → pipeline/CLI/lock | Done |
| 6–7 | TTS + dub | Done |
| 10 | FastAPI UI `127.0.0.1` | Done |
| 11–12 | Direct URL + batch | Done (2026-08-27) |
| 13 | Douyin Source + UI ingest/library | Done — live e2e 2026-08-27 |
