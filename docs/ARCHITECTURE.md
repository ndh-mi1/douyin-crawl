# ARCHITECTURE

Target architecture for the translation/dubbing pipeline. Only parts that exist in code today are marked as **implemented**; the rest is **planned**.

**Policy:** free + output-quality first; offline backends are fallbacks (see `DECISIONS.md`).

## Pipeline overview

```text
INPUT
  ↓
DOUYIN SOURCE         (planned — mandatory; modular strategies)
  channel/account discovery → video discovery → metadata → media acquire → validate
  ↓
VIDEO SOURCE          (LocalFileSource + DirectUrlSource implemented; Douyin → local path)
  ↓
AUDIO EXTRACTION      (implemented)
  ↓
ASR (Whisper)         (implemented)
  ↓
TRANSLATION           (implemented — auto Google→MyMemory)
  ↓
REVIEW (optional)     (implemented — UI pause `waiting_review` + continue)
  ↓
TTS                   (implemented — Edge NamMinh default; natural-pace + backlog tempo)
  ↓
SUBTITLE              (implemented — when dubbing, timings follow TTS)
  ↓
AUDIO MIX / DUB       (implemented — Demucs keep-music default; loudnorm)
  ↓
RENDER                (implemented — burn ASS; optional dub / mix)
  ↓
OUTPUT / BATCH        (implemented — `--batch` / `--batch-dir`)
```

**Hard rule:** The core pipeline must **not** import a concrete Douyin strategy. It consumes a **local video path** produced by ingestion / `VideoSource`.

### Douyin ingestion component (implemented)

```text
core/douyin_source/
  ├── resolver.py          # video vs account URL
  ├── discovery.py         # list recent videos (limit N)
  ├── strategies/ytdlp.py  # YtDlpStrategy + flat extract
  ├── state.py             # dedupe ingested ids
  └── service.py           # ingest_douyin_url → AcquireResult[]
       └── local path → run_pipeline / batch / UI
```

---

## Stage contracts (planned typed flow)

Suggested shared model (to be introduced when ASR lands; do not invent unused modules early):

```text
TranscriptSegment
  start: float
  end: float
  text: str                 # source language
  translation: str | None   # target language
```

Timestamps must be preserved across translation, subtitles, and TTS alignment.

---

## Stage details

### 1. INPUT

| | |
|--|--|
| **Responsibility** | User provides a local path (CLI/UI) or optional future URL string |
| **Input** | Path / source string |
| **Output** | Resolved source identifier for `VideoSource` |
| **Dependencies** | CLI/UI only |
| **Failure modes** | Missing args; empty path |

### 2. VIDEO SOURCE

| | |
|--|--|
| **Responsibility** | Obtain a readable local video file |
| **Input** | `source: str`, `output_path: str` |
| **Output** | Local video path |
| **Dependencies** | Filesystem; optional future network only for explicit public URL providers |
| **Failure modes** | Missing file, bad extension, unreadable, empty, refuse overwrite, FFmpeg missing (validation) |
| **Implemented** | `VideoSource` ABC, `LocalFileSource`, `DirectUrlSource`, Douyin dispatch via `core/douyin_source/` |
| **Douyin** | `YtDlpStrategy`; env `DOUYIN_COOKIES_FILE`, `DOUYIN_DEFAULT_LIMIT` |

### 3. AUDIO EXTRACTION

| | |
|--|--|
| **Responsibility** | Extract mono 16 kHz PCM WAV via FFmpeg |
| **Input** | Video path |
| **Output** | WAV path |
| **Dependencies** | FFmpeg (`core/ffmpeg_utils.py`) |
| **Failure modes** | FFmpeg failure, bad codec, disk full, refuse overwrite |
| **Implemented** | `extract_audio` in `core/audio.py` |

### 4. ASR

| | |
|--|--|
| **Responsibility** | Chinese speech → timed text segments |
| **Input** | WAV path |
| **Output** | `list[TranscriptSegment]` (+ optional JSON) |
| **Dependencies** | faster-whisper; model cache |
| **Failure modes** | Package/model missing, CUDA unavailable (fallback), empty transcript, corrupt audio |
| **Implemented** | `core/transcriber.py` (`WhisperModelHolder`, `transcribe_audio`, JSON helpers) |

### 5. TRANSLATION

| | |
|--|--|
| **Responsibility** | zh → vi per segment; order preserved |
| **Input** | `list[TranscriptSegment]` |
| **Output** | Same fields with `translation` filled |
| **Dependencies** | Argos Translate (+ language packs); optional en pivot; optional glossary mask |
| **Failure modes** | Package missing, language pack missing (clear setup error; no silent online API) |
| **Implemented** | `core/translator.py` + `core/translator_glossary.py` (chunk translate + glossary) |

### 6. SUBTITLE

| | |
|--|--|
| **Responsibility** | ASS (+ optional SRT) from translations + timestamps |
| **Input** | Translated segments + style config |
| **Output** | `.ass` / `.srt` paths |
| **Dependencies** | Config (`SUBTITLE_*`, `MAX_CHARS_PER_LINE`) |
| **Failure modes** | Invalid timing, empty text, refuse overwrite, ASS escape bugs |
| **Implemented** | `core/subtitle.py` (`wrap_subtitle_lines`, `expand_segments_for_subtitles`, `generate_subtitles`) |

### 7. TTS

| | |
|--|--|
| **Responsibility** | Vietnamese speech audio aligned to segments |
| **Input** | Translated segments |
| **Output** | Per-segment clips + one timeline WAV |
| **Dependencies** | edge-tts (default, network); optional Piper / eSpeak / System.Speech / pyttsx3; FFmpeg |
| **Failure modes** | Network/edge failure, engine/model missing, synthesis failure, timing drift |
| **Implemented** | `core/tts.py` (`edge` NamMinhNeural default; offline backends; natural schedule) |

### 8. AUDIO MIX / DUB

| | |
|--|--|
| **Responsibility** | Combine original video timing with Vietnamese audio policy |
| **Input** | Original video/audio + TTS timeline (+ optional instrumental) |
| **Output** | Mixed WAV and/or muxed into final MP4 |
| **Dependencies** | FFmpeg; Demucs for keep-music separation |
| **Failure modes** | Sync mismatch, loudness issues, missing audio stream, Demucs failure |
| **Implemented** | `core/separator.py`, `core/mixer.py`; `render_subtitle(..., mix_with_original=…)` |

### 9. RENDER

| | |
|--|--|
| **Responsibility** | Burn ASS + mux audio into final MP4 |
| **Input** | Video + subtitle (+ optional dub audio) |
| **Output** | `output/*_vi.mp4` |
| **Dependencies** | FFmpeg |
| **Failure modes** | Encode failure, Windows ASS path escaping, missing files |
| **Implemented** | `core/renderer.py` (`render_subtitle`; audio copy by default; dub replace or duck-mix) |

### 10. OUTPUT / JOB METADATA

| | |
|--|--|
| **Responsibility** | Job directory, JSON status, logs |
| **Input** | Pipeline stages |
| **Output** | Artifacts under `temp/jobs/<id>/`, `output/`, `logs/` |
| **Dependencies** | Filesystem only (no DB) |
| **Implemented** | `core/pipeline.py` (`create_job_paths`, `write_status` / `read_status`, `run_pipeline`) |

---

## Module boundaries (target layout)

```text
app.py                 # CLI
webui.py               # local FastAPI UI (127.0.0.1)
config.py              # settings
core/
  downloader.py        # VideoSource only (no pipeline imports upward)
  audio.py             # FFmpeg extract
  transcriber.py       # ASR (faster-whisper)
  translator.py        # MT (Argos)
  translator_glossary.py
  subtitle.py          # ASS/SRT
  tts.py               # TTS (edge NamMinh default; Piper/SAPI offline)
  separator.py         # Demucs keep-music
  mixer.py             # dub mix
  renderer.py          # final encode
  pipeline.py          # orchestration + job status JSON
  ffmpeg_utils.py      # shared FFmpeg discovery
  errors.py            # typed errors
```

Dependency direction: `pipeline` → stage modules → `ffmpeg_utils` / `errors` / `config`.  
Stage modules must not import URL-specific downloaders.

---

## Configuration surface (already in `config.py`)

Whisper, languages, subtitle style, TTS/dub volumes, output codecs/CRF, directory roots (`JOBS_DIR` under `temp/jobs`). Extend carefully; document new keys in `DECISIONS.md` when semantics change.
