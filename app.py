"""CLI entry point for the local video translation tool."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import config
from core.batch import collect_batch_videos, run_batch
from core.douyin_source import is_douyin_url
from core.downloader import resolve_input_sources
from core.errors import AppError
from core.pipeline import run_pipeline

__version__ = "0.1.0"


def _setup_logging(*, verbose: bool = False) -> None:
    config.ensure_directories()
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()

    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s [%(name)s] %(message)s"
    )
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(formatter)
    console.setLevel(logging.INFO if verbose else logging.WARNING)
    root.addHandler(console)

    file_handler = logging.FileHandler(config.LOG_FILE, encoding="utf-8")
    file_handler.setFormatter(formatter)
    file_handler.setLevel(logging.INFO)
    root.addHandler(file_handler)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="app.py",
        description=(
            "Local-first Chinese-to-Vietnamese video subtitle/dubbing tool. "
            "Pipeline: validate -> audio -> ASR -> translate -> subtitles "
            "[-> TTS] -> render MP4."
        ),
        epilog=(
            "Examples:\n"
            "  python app.py input/download.mp4\n"
            "  python app.py input/download.mp4 --dub\n"
            "  python app.py https://www.douyin.com/video/7123 --dub\n"
            "  python app.py https://www.douyin.com/user/MS4w... --douyin-limit 4\n"
            "  python app.py --batch-dir input/\n"
            "  python app.py a.mp4 b.mp4 --batch\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "videos",
        nargs="*",
        default=None,
        help="Local path(s), Douyin URL(s), and/or direct HTTP(S) media URL(s)",
    )
    parser.add_argument(
        "--input",
        "-i",
        dest="input_path",
        default=None,
        help="Single local path / Douyin URL / direct media URL",
    )
    parser.add_argument(
        "--douyin-limit",
        type=int,
        default=config.DOUYIN_DEFAULT_LIMIT,
        help=f"Max videos when ingesting a Douyin account URL (default {config.DOUYIN_DEFAULT_LIMIT})",
    )
    parser.add_argument(
        "--douyin-force",
        action="store_true",
        help="Re-download Douyin ids even if already in temp/douyin_state.json",
    )
    parser.add_argument(
        "--batch",
        action="store_true",
        help="Process multiple positional videos sequentially (isolated jobs)",
    )
    parser.add_argument(
        "--batch-dir",
        dest="batch_dir",
        default=None,
        help="Process all supported videos in a directory (non-recursive)",
    )
    parser.add_argument(
        "--stop-on-error",
        action="store_true",
        help="With --batch/--batch-dir, stop at the first failure",
    )
    parser.add_argument(
        "--output",
        "-o",
        dest="output_path",
        default=None,
        help="Final MP4 path for single-job mode (default: output/{stem}_vi.mp4)",
    )
    parser.add_argument(
        "--job-id",
        default=None,
        help="Optional job id for temp/jobs/<id>/ (default: timestamp_stem)",
    )
    parser.add_argument(
        "--model",
        default=config.WHISPER_MODEL,
        help=f"Whisper model name (default: {config.WHISPER_MODEL})",
    )
    parser.add_argument(
        "--device",
        default=config.WHISPER_DEVICE,
        help=f"Whisper device: auto|cuda|cpu (default: {config.WHISPER_DEVICE})",
    )
    parser.add_argument(
        "--dub",
        action="store_true",
        help=(
            "Vietnamese TTS dubbing. Default: remove original vocals, keep music "
            "bed (Demucs), mix with TTS."
        ),
    )
    parser.add_argument(
        "--keep-music",
        action="store_true",
        help="With --dub, keep separated music bed (default when --dub is set).",
    )
    parser.add_argument(
        "--duck-original",
        action="store_true",
        help=(
            "With --dub, mix a very quiet full original track under TTS "
            "(no vocal separation)."
        ),
    )
    parser.add_argument(
        "--replace-audio",
        action="store_true",
        help="With --dub, use TTS-only audio (discard original music too).",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Print INFO logs to stderr (in addition to logs/app.log)",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _collect_sources(args: argparse.Namespace) -> list[str]:
    sources: list[str] = []
    if args.input_path:
        sources.append(str(args.input_path))
    if args.videos:
        sources.extend(str(v) for v in args.videos)
    return sources


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _setup_logging(verbose=bool(args.verbose))
    logger = logging.getLogger("app")

    do_dub = bool(args.dub)
    keep_music = bool(do_dub and not args.replace_audio and not args.duck_original)
    if args.keep_music:
        keep_music = True

    try:
        batch_mode = bool(args.batch_dir) or bool(args.batch)
        sources = _collect_sources(args)

        if batch_mode:
            if args.output_path or args.job_id:
                raise AppError(
                    stage="cli",
                    reason="--output / --job-id are for single-job mode only "
                    "(batch writes output/{stem}_vi.mp4 per file).",
                )
            paths = collect_batch_videos(
                paths=sources or None,
                batch_dir=args.batch_dir,
            )
            print(f"BATCH: {len(paths)} video(s)", flush=True)

            def batch_progress(label: str) -> None:
                print(label, flush=True)

            batch = run_batch(
                paths,
                dub=do_dub,
                keep_music=keep_music,
                replace_audio=bool(args.replace_audio),
                duck_original=bool(args.duck_original),
                model=args.model,
                device=args.device,
                progress=batch_progress,
                stop_on_error=bool(args.stop_on_error),
            )
            print("BATCH DONE")
            print(f"  Batch id    : {batch.batch_id}")
            print(f"  Summary JSON: {batch.summary_path}")
            print(f"  OK / error  : {batch.ok_count} / {batch.error_count}")
            for item in batch.items:
                mark = "OK" if item.status == "done" else "ERR"
                detail = item.output or item.error or ""
                print(f"  [{mark}] {item.source} → {detail}")
            return 0 if batch.error_count == 0 else 1

        if not sources:
            raise AppError(
                stage="cli",
                reason=(
                    "No video path provided. Usage: python app.py input/test.mp4 "
                    "or python app.py https://www.douyin.com/video/... (see --help)"
                ),
            )
        if len(sources) > 1:
            raise AppError(
                stage="cli",
                reason="Multiple videos require --batch (or use --batch-dir).",
            )

        raw = sources[0]
        if is_douyin_url(raw):
            print(
                f"[douyin] Ingesting (limit={args.douyin_limit})…",
                flush=True,
            )
        local_paths = resolve_input_sources(
            raw,
            douyin_limit=int(args.douyin_limit),
            douyin_force=bool(args.douyin_force),
        )
        if len(local_paths) > 1:
            print(f"BATCH from Douyin: {len(local_paths)} video(s)", flush=True)

            def batch_progress(label: str) -> None:
                print(label, flush=True)

            batch = run_batch(
                local_paths,
                dub=do_dub,
                keep_music=keep_music,
                replace_audio=bool(args.replace_audio),
                duck_original=bool(args.duck_original),
                model=args.model,
                device=args.device,
                progress=batch_progress,
                stop_on_error=bool(args.stop_on_error),
            )
            print("BATCH DONE")
            print(f"  Batch id    : {batch.batch_id}")
            print(f"  Summary JSON: {batch.summary_path}")
            print(f"  OK / error  : {batch.ok_count} / {batch.error_count}")
            for item in batch.items:
                mark = "OK" if item.status == "done" else "ERR"
                detail = item.output or item.error or ""
                print(f"  [{mark}] {item.source} → {detail}")
            return 0 if batch.error_count == 0 else 1

        video_path = local_paths[0]
        total_steps = 8 if do_dub else 6
        step = 0

        def progress(label: str) -> None:
            nonlocal step
            step += 1
            print(f"[{step}/{total_steps}] {label}", flush=True)

        result = run_pipeline(
            video_path,
            dub=do_dub,
            keep_music=keep_music,
            replace_audio=bool(args.replace_audio),
            duck_original=bool(args.duck_original),
            model=args.model,
            device=args.device,
            output_path=args.output_path,
            job_id=args.job_id,
            progress=progress,
        )
    except AppError as exc:
        logger.error("%s", exc)
        print(f"ERROR: {exc}", file=sys.stderr, flush=True)
        return 1

    print("DONE")
    print(f"Output: {result.output}")
    print(f"  Job id     : {result.job_id}")
    print(f"  Status JSON: {result.status_path}")
    print(f"  Video      : {result.video}")
    print(f"  Audio      : {result.audio}")
    print(f"  Transcript : {result.transcript} ({len(result.segments)} segments)")
    print(f"  ASS        : {result.ass}")
    print(f"  SRT        : {result.srt}")
    if result.dub is not None:
        print(f"  Dub WAV    : {result.dub}")
        mode = "duck original" if result.mix_with_original else "replace audio"
        print(f"  Mix mode   : {mode}")
    print(f"  FFmpeg     : {result.ffmpeg}")
    print(f"  Model      : {result.model} (device={result.device})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
