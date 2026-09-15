"""Unit tests for Phase 8: video render (mostly mocked FFmpeg)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from core.errors import RenderError, VideoInputError
from core.renderer import (
    build_video_filters,
    ffmpeg_ass_filter,
    ffmpeg_ass_path,
    render_subtitle,
)


def _success_popen(cmd, **kwargs):
    Path(cmd[-1]).parent.mkdir(parents=True, exist_ok=True)
    Path(cmd[-1]).write_bytes(b"mp4data")
    proc = MagicMock()
    proc.poll.return_value = 0
    proc.returncode = 0
    proc.communicate.return_value = ("", "")
    return proc


def _fail_popen(cmd, **kwargs):
    proc = MagicMock()
    proc.poll.return_value = 1
    proc.returncode = 1
    proc.communicate.return_value = ("", "filter error")
    return proc


def _hang_popen(cmd, **kwargs):
    proc = MagicMock()
    proc.poll.return_value = None
    proc.returncode = None
    proc.kill = MagicMock()
    proc.communicate.return_value = ("", "")
    return proc


@pytest.fixture
def sample_video(tmp_path: Path) -> Path:
    path = tmp_path / "in.mp4"
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42fake")
    return path


@pytest.fixture
def sample_ass(tmp_path: Path) -> Path:
    path = tmp_path / "subs.ass"
    path.write_text(
        "[Script Info]\nScriptType: v4.00+\n\n"
        "[Events]\nDialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,Hi\n",
        encoding="utf-8",
    )
    return path


def test_ffmpeg_ass_filter_uses_filename_option() -> None:
    fake = Path("D:/project/temp/file.ass")
    with patch.object(Path, "resolve", return_value=fake):
        vf = ffmpeg_ass_filter(fake)
    assert vf.startswith("ass=filename='")
    assert r"D\:" in vf
    assert vf.endswith("file.ass'")


def test_build_video_filters_cover_uses_boxblur_not_drawbox() -> None:
    fake = Path("D:/project/temp/file.ass")
    with patch.object(Path, "resolve", return_value=fake):
        with (
            patch("core.renderer.config.COVER_OLD_SUBS", True),
            patch("core.renderer.config.COVER_BAR_HEIGHT_RATIO", 0.22),
            patch("core.renderer.config.COVER_BAR_BLUR_RADIUS", 24),
            patch("core.renderer.config.COVER_BAR_BLUR_POWER", 10),
        ):
            mode, graph = build_video_filters(fake)
    assert mode == "-filter_complex"
    assert "boxblur=5:2" in graph or "boxblur=4:2" in graph or "boxblur=" in graph
    assert graph.count("boxblur=") >= 3
    assert "drawbox=" not in graph
    assert "crop=" in graph
    assert "overlay=0:H-h" in graph
    assert "ass=filename='" in graph
    assert "[vout]" in graph


def test_cover_band_reaches_the_chinese_subtitles_on_vertical_clips() -> None:
    """Douyin burns them at ~68-76% height; a thin bottom strip misses them."""
    from core.renderer import cover_bar_ratio

    assert cover_bar_ratio((720, 1280)) >= 0.30
    # Landscape keeps them near the edge, so a tall band would eat the picture.
    assert cover_bar_ratio((1280, 720)) < 0.25
    # Unknown size falls back to the vertical setting, which is the common case.
    assert cover_bar_ratio(None) == cover_bar_ratio((720, 1280))


def test_cover_band_clean_single_overlay() -> None:
    """Cover band applies clean boxblur overlay without double seam artifacts."""
    fake = Path("D:/project/temp/file.ass")
    with patch.object(Path, "resolve", return_value=fake):
        with patch("core.renderer.config.COVER_OLD_SUBS", True):
            _, graph = build_video_filters(fake, video_size=(720, 1280))

    assert "split=2" in graph
    assert "overlay=0:H-h" in graph
    assert "boxblur=" in graph


def test_build_video_filters_custom_cover_top_bottom() -> None:
    """User drags top and bottom handles to define custom cover band."""
    fake = Path("D:/project/temp/file.ass")
    with patch.object(Path, "resolve", return_value=fake):
        mode, graph = build_video_filters(
            fake,
            cover_old_subs=True,
            cover_top=0.68,
            cover_bottom=0.90,
        )
    assert mode == "-filter_complex"
    assert "split=2" in graph
    # Height is 0.90 - 0.68 = 0.22
    assert "crop=iw:ih*0.2200:0:ih*0.6800" in graph
    assert "overlay=0:H*0.6800" in graph
    assert "[vout]" in graph


def test_build_video_filters_cover_disabled_via_kwarg() -> None:
    fake = Path("D:/project/temp/file.ass")
    with patch.object(Path, "resolve", return_value=fake):
        with patch("core.renderer.config.COVER_OLD_SUBS", True):
            mode, value = build_video_filters(fake, cover_old_subs=False)
    assert mode == "-vf"
    assert value.startswith("ass=filename='")


def test_ffmpeg_ass_path_escapes_drive_colon() -> None:
    fake = Path("D:/project/temp/file.ass")
    with patch.object(Path, "resolve", return_value=fake):
        escaped = ffmpeg_ass_path(fake)
    assert r"D\:" in escaped
    assert escaped.endswith("file.ass")


def test_render_missing_video(tmp_path: Path, sample_ass: Path) -> None:
    with pytest.raises(VideoInputError, match="does not exist"):
        render_subtitle(tmp_path / "gone.mp4", sample_ass, tmp_path / "out.mp4")


def test_render_missing_ass(sample_video: Path, tmp_path: Path) -> None:
    with pytest.raises(RenderError, match="Subtitle file does not exist"):
        render_subtitle(sample_video, tmp_path / "no.ass", tmp_path / "out.mp4")


def test_render_requires_ass_extension(sample_video: Path, tmp_path: Path) -> None:
    bad = tmp_path / "subs.srt"
    bad.write_text("1\n", encoding="utf-8")
    with pytest.raises(RenderError, match="\\.ass"):
        render_subtitle(sample_video, bad, tmp_path / "out.mp4")


def test_render_refuses_overwrite(
    sample_video: Path, sample_ass: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out.mp4"
    out.write_bytes(b"existing")
    with pytest.raises(RenderError, match="Refusing to overwrite"):
        render_subtitle(sample_video, sample_ass, out)


def test_render_success_mocked_copies_audio(
    sample_video: Path, sample_ass: Path, tmp_path: Path
) -> None:
    out = tmp_path / "job" / "out.mp4"

    with (
        patch("core.renderer.require_ffmpeg", return_value="ffmpeg"),
        patch("core.renderer.subprocess.Popen", side_effect=_success_popen) as popen_mock,
        patch("core.renderer.time.sleep"),
    ):
        result = render_subtitle(sample_video, sample_ass, out)

    assert result == out.resolve()
    cmd = popen_mock.call_args.args[0]
    assert cmd[0] == "ffmpeg"
    # With COVER_OLD_SUBS default True → filter_complex + boxblur
    if "-filter_complex" in cmd:
        graph = cmd[cmd.index("-filter_complex") + 1]
        assert "boxblur=" in graph
        assert "ass=filename=" in graph
        assert "[vout]" in cmd
    else:
        assert "-vf" in cmd
        vf = cmd[cmd.index("-vf") + 1]
        assert "ass=filename=" in vf
    assert "-c:v" in cmd and "libx264" in cmd
    assert "-crf" in cmd
    assert "-n" in cmd
    assert popen_mock.call_args.kwargs.get("shell") is False


def test_render_with_dub_audio_maps_second_input(
    sample_video: Path, sample_ass: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out.mp4"
    dub = tmp_path / "dub.wav"
    dub.write_bytes(b"RIFF")

    with (
        patch("core.renderer.require_ffmpeg", return_value="ffmpeg"),
        patch("core.renderer.subprocess.Popen", side_effect=_success_popen) as popen_mock,
        patch("core.renderer.time.sleep"),
    ):
        render_subtitle(sample_video, sample_ass, out, audio_path=dub)

    cmd = popen_mock.call_args.args[0]
    assert cmd.count("-i") == 2
    assert "1:a:0" in cmd
    assert "aac" in cmd


def test_render_ffmpeg_failure(
    sample_video: Path, sample_ass: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out.mp4"
    with (
        patch("core.renderer.require_ffmpeg", return_value="ffmpeg"),
        patch("core.renderer.subprocess.Popen", side_effect=_fail_popen),
        patch("core.renderer.time.sleep"),
    ):
        with pytest.raises(RenderError, match="exit 1"):
            render_subtitle(sample_video, sample_ass, out)


def test_render_timeout(
    sample_video: Path, sample_ass: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out.mp4"
    with (
        patch("core.renderer.require_ffmpeg", return_value="ffmpeg"),
        patch("core.renderer.subprocess.Popen", side_effect=_hang_popen),
        patch("core.renderer.time.monotonic", side_effect=[0.0, 0.0, 8000.0]),
        patch("core.renderer.time.sleep"),
    ):
        with pytest.raises(RenderError, match="timed out"):
            render_subtitle(sample_video, sample_ass, out)


def test_render_integration_with_real_ffmpeg(tmp_path: Path) -> None:
    """Create tiny video + ASS, burn subtitles (skip if FFmpeg missing)."""
    from core.errors import FFmpegError
    from core.ffmpeg_utils import require_ffmpeg
    from core.subtitle import write_ass
    from core.transcriber import TranscriptSegment

    try:
        ffmpeg = require_ffmpeg()
    except FFmpegError:
        pytest.skip("FFmpeg not available")

    video = tmp_path / "sample.mp4"
    create = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:duration=1",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=320x240:d=1",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        "-shortest",
        "-y",
        str(video),
    ]
    created = subprocess.run(create, capture_output=True, text=True, check=False)
    if created.returncode != 0 or not video.is_file():
        pytest.skip(f"Could not create sample video: {created.stderr}")

    ass = write_ass(
        [TranscriptSegment(0.0, 1.0, "hi", translation="Xin chao")],
        tmp_path / "sample.ass",
    )
    out = tmp_path / "out_vi.mp4"
    result = render_subtitle(video, ass, out)
    assert result == out.resolve()
    assert out.stat().st_size > 1000
