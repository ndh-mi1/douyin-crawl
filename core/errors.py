"""Typed application errors with stage + human-readable reason."""

from __future__ import annotations


class AppError(Exception):
    """Base error for the video translation tool."""

    def __init__(self, stage: str, reason: str) -> None:
        self.stage = stage
        self.reason = reason
        super().__init__(f"[{stage}] {reason}")


class VideoInputError(AppError):
    """Invalid or unreadable video input."""

    def __init__(self, reason: str, stage: str = "validate_input") -> None:
        super().__init__(stage=stage, reason=reason)


class FFmpegError(AppError):
    """FFmpeg missing or failed."""

    def __init__(self, reason: str, stage: str = "ffmpeg") -> None:
        super().__init__(stage=stage, reason=reason)


class TranscriptionError(AppError):
    """Speech-to-text failure."""

    def __init__(self, reason: str, stage: str = "transcribe") -> None:
        super().__init__(stage=stage, reason=reason)


class TranslationError(AppError):
    """Local translation failure."""

    def __init__(self, reason: str, stage: str = "translate") -> None:
        super().__init__(stage=stage, reason=reason)


class SubtitleError(AppError):
    """Subtitle generation failure."""

    def __init__(self, reason: str, stage: str = "subtitle") -> None:
        super().__init__(stage=stage, reason=reason)


class RenderError(AppError):
    """Final video render failure."""

    def __init__(self, reason: str, stage: str = "render") -> None:
        super().__init__(stage=stage, reason=reason)


class TTSError(AppError):
    """Text-to-speech / dubbing failure."""

    def __init__(self, reason: str, stage: str = "tts") -> None:
        super().__init__(stage=stage, reason=reason)


class PipelineError(AppError):
    """Job / pipeline orchestration failure."""

    def __init__(self, reason: str, stage: str = "pipeline") -> None:
        super().__init__(stage=stage, reason=reason)


class SeparationError(AppError):
    """Vocal / music separation failure."""

    def __init__(self, reason: str, stage: str = "separate") -> None:
        super().__init__(stage=stage, reason=reason)


class DouyinSourceError(AppError):
    """Douyin discovery / media acquisition failure."""

    def __init__(self, reason: str, stage: str = "douyin_source") -> None:
        super().__init__(stage=stage, reason=reason)

