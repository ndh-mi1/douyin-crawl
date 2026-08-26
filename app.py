"""CLI entry point for the local video translation tool."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import config
from core.errors import AppError
from core.pipeline import run_pipeline

__version__ = "0.1.0"


def _setup_logging(*, verbose: bool = False) -> None:
    config.ensure_directories()
    root = logging.getLogger()
    # Reset handlers so --verbose can change console level across calls.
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
            "  python app.py input/download.mp4 -o output/custom_vi.mp4 -v\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "video",
        nargs="?",
        default=None,
        help="Path to a local video file (e.g. input/test.mp4)",
    )
    parser.add_argument(
        "--input",
        "-i",
        dest="input_path",
        default=None,
        help="Path to a local video file (alternative to positional argument)",
    )
    parser.add_argument(
        "--output",
        "-o",
        dest="output_path",
        default=None,
        help="Final MP4 path (default: output/{stem}_vi.mp4)",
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


def resolve_input_path(args: argparse.Namespace) -> Path:
    raw = args.input_path or args.video
    if not raw:
        raise AppError(
            stage="cli",
            reason=(
                "No video path provided. Usage: python app.py input/test.mp4 "
                "(see --help for options)"
            ),
        )
    return Path(raw)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _setup_logging(verbose=bool(args.verbose))
    logger = logging.getLogger("app")

    try:
        video_path = resolve_input_path(args)
        do_dub = bool(args.dub)
        total_steps = 8 if do_dub else 6
        # Default dub policy: keep music via Demucs.
        keep_music = bool(do_dub and not args.replace_audio and not args.duck_original)
        if args.keep_music:
            keep_music = True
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
