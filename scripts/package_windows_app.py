"""Package the Windows Desktop App into a standalone portable zip."""

from __future__ import annotations

import logging
import os
import shutil
import sys
import zipfile
from pathlib import Path

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("package_app")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = PROJECT_ROOT / "dist"
DIST_ZIP = DIST_DIR / "douyintrans-App-Windows.zip"
LEGACY_DIST_ZIP = DIST_DIR / "Douyin-Vi-App-Windows.zip"


def ensure_bundled_binaries() -> Path:
    """Ensure ffmpeg.exe and ffprobe.exe exist in PROJECT_ROOT/bin."""
    bin_dir = PROJECT_ROOT / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg_target = bin_dir / "ffmpeg.exe"
    ffprobe_target = bin_dir / "ffprobe.exe"

    if not ffmpeg_target.is_file() or not ffprobe_target.is_file():
        # Try to locate from system
        sys_ffmpeg = shutil.which("ffmpeg")
        sys_ffprobe = shutil.which("ffprobe")

        # Fallback to winget common location if not on path
        if not sys_ffmpeg:
            winget_pattern = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Packages"
            if winget_pattern.is_dir():
                for p in winget_pattern.glob("**/ffmpeg.exe"):
                    sys_ffmpeg = str(p)
                    probe = p.parent / "ffprobe.exe"
                    if probe.is_file():
                        sys_ffprobe = str(probe)
                    break

        if sys_ffmpeg and not ffmpeg_target.is_file():
            logger.info("Copying ffmpeg from %s to %s", sys_ffmpeg, ffmpeg_target)
            try:
                shutil.copy2(sys_ffmpeg, ffmpeg_target)
            except Exception as e:
                logger.warning("Failed to copy ffmpeg: %s", e)

        if sys_ffprobe and not ffprobe_target.is_file():
            logger.info("Copying ffprobe from %s to %s", sys_ffprobe, ffprobe_target)
            try:
                shutil.copy2(sys_ffprobe, ffprobe_target)
            except Exception as e:
                logger.warning("Failed to copy ffprobe: %s", e)

    return bin_dir


def build_package(include_ffmpeg: bool = True) -> Path:
    """Build Douyin-Vi-App-Windows.zip."""
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    if include_ffmpeg:
        ensure_bundled_binaries()

    temp_stage = DIST_DIR / "_staging"
    if temp_stage.exists():
        shutil.rmtree(temp_stage, ignore_errors=True)
    temp_stage.mkdir(parents=True, exist_ok=True)

    target_app_dir = temp_stage / "Douyin-Vi-App"
    target_app_dir.mkdir(parents=True, exist_ok=True)

    # 1. Copy root essential files (non-Python kept as-is)
    text_files = ["Chay-App.bat", "requirements.txt"]
    for fname in text_files:
        src = PROJECT_ROOT / fname
        if src.is_file():
            shutil.copy2(src, target_app_dir / fname)

    # 1b. Compile root Python files to .pyc (hide source code 100%)
    import py_compile
    py_root_files = ["webui.py", "app.py", "config.py"]
    for fname in py_root_files:
        src = PROJECT_ROOT / fname
        if src.is_file():
            dest_pyc = target_app_dir / (fname + "c")
            try:
                py_compile.compile(str(src), cfile=str(dest_pyc), doraise=True)
                logger.info("Compiled %s -> %s (source omitted)", fname, dest_pyc.name)
            except py_compile.PyCompileError as e:
                logger.warning("Failed to compile %s: %s — copying source instead", fname, e)
                shutil.copy2(src, target_app_dir / fname)

    # 2. Copy directories (no scripts/ or legacy webui_static)
    copy_dirs = ["assets"]
    for dname in copy_dirs:
        src = PROJECT_ROOT / dname
        dest = target_app_dir / dname
        if src.is_dir():
            shutil.copytree(
                src,
                dest,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.log", "*.tmp"),
            )

    # 2b. Copy core/ with compiled .pyc files (hide source 100%)
    core_src = PROJECT_ROOT / "core"
    core_dest = target_app_dir / "core"
    if core_src.is_dir():
        import compileall
        shutil.copytree(
            core_src,
            core_dest,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.log", "*.tmp"),
        )
        # Compile all .py in core/ directly to .pyc (legacy mode = in-place)
        compileall.compile_dir(str(core_dest), force=True, quiet=1, legacy=True)
        # Remove all original .py source files to protect intellectual property
        removed_count = 0
        for py_file in core_dest.rglob("*.py"):
            py_file.unlink()
            removed_count += 1
        # Also clean up any accidental __pycache__ folders
        for pycache in core_dest.rglob("__pycache__"):
            shutil.rmtree(pycache, ignore_errors=True)
        logger.info("Compiled core/ to .pyc and removed %d .py source files", removed_count)

    frontend_out = PROJECT_ROOT / "frontend" / "out"
    if frontend_out.is_dir():
        dest_frontend = target_app_dir / "frontend" / "out"
        shutil.copytree(
            frontend_out,
            dest_frontend,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.tmp"),
        )

    # 3. Copy bin/ (ffmpeg, ffprobe) if available
    local_bin = PROJECT_ROOT / "bin"
    if local_bin.is_dir() and any(local_bin.iterdir()):
        dest_bin = target_app_dir / "bin"
        dest_bin.mkdir(parents=True, exist_ok=True)
        for bin_file in local_bin.glob("*.exe"):
            shutil.copy2(bin_file, dest_bin / bin_file.name)

    # 4. Create empty workspace folders
    for empty_folder in ["output", "temp", "input", "logs"]:
        (target_app_dir / empty_folder).mkdir(parents=True, exist_ok=True)
        # Add a .gitkeep or readme
        with open(target_app_dir / empty_folder / ".keep", "w", encoding="utf-8") as f:
            f.write("")

    # 4b. Create user quick start guide
    user_guide = target_app_dir / "HUONG-DAN-SU-DUNG.txt"
    with open(user_guide, "w", encoding="utf-8") as f:
        f.write(
            "===================================================================\n"
            "  DOUYINTRANS 2.0 - PHẦN MỀM DỊCH & LỒNG TIẾNG VIDEO DOUYIN SANG VIỆT\n"
            "===================================================================\n\n"
            "1. HƯỚNG DẪN KHỞI CHẠY (CHỈ 1 BƯỚC):\n"
            "   - Nhấp đúp vào file: 'Chay-App.bat'\n"
            "   - Lần đầu tiên chạy, ứng dụng sẽ tự động kiểm tra và chuẩn bị môi\n"
            "     trường (Zero-Setup). Quá trình này chỉ diễn ra 1 lần duy nhất.\n"
            "   - Cửa sổ trình duyệt sẽ tự động mở trang Workspace: http://127.0.0.1:8765/dich-le\n\n"
            "2. CÁCH SỬ DỤNG DỊCH VIDEO:\n"
            "   - Bước 1: Dán đường link video Douyin (hoặc chọn file MP4 từ máy).\n"
            "   - Bước 2: Chọn giọng đọc (NamMinh Neural chuẩn xịn), dải mờ che sub.\n"
            "   - Bước 3: Bấm 'Bắt đầu dịch & lồng tiếng'.\n"
            "   - Bước 4: Sau 2-3 phút, xem trước video và bấm 'Tải Video MP4'.\n"
            "   - Video thành phẩm được tự động lưu trong thư mục: 'output/'\n\n"
            "3. SỬ DỤNG GOOGLE GEMINI API RIÊNG (TÙY CHỌN - MIỄN PHÍ):\n"
            "   - Nếu bạn muốn dùng hạn mức AI riêng siêu tốc, hãy lấy key miễn phí tại:\n"
            "     https://aistudio.google.com/app/apikey\n"
            "   - Dán key vào ô 'Google Gemini API Riêng' trong mục Nâng Cao trên giao diện.\n\n"
            "4. HỖ TRỢ KỸ THUẬT & LIÊN HỆ:\n"
            "   - Website: https://douyintrans.vercel.app\n"
            "   - Hotline / Zalo hỗ trợ khách hàng: Xem chi tiết trên trang chủ hoặc liên hệ admin.\n"
            "===================================================================\n"
        )

    # 5. Create starter config
    secrets_example = target_app_dir / "temp" / "local_secrets.env.example"
    with open(secrets_example, "w", encoding="utf-8") as f:
        f.write("# Dan GEMINI_API_KEY cua ban vao day neu muon dung AI ca nhan:\n")
        f.write("# GEMINI_API_KEY=AIzaSy...\n")

    logger.info("Compressing into %s...", DIST_ZIP)
    # 6. Zip into DIST_ZIP
    with zipfile.ZipFile(DIST_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for root, _, files in os.walk(temp_stage):
            for file in files:
                file_path = Path(root) / file
                arcname = file_path.relative_to(temp_stage)
                zf.write(file_path, arcname)

    # Cleanup staging
    shutil.rmtree(temp_stage, ignore_errors=True)
    try:
        shutil.copy2(DIST_ZIP, LEGACY_DIST_ZIP)
    except Exception as exc:
        logger.warning("Could not copy to legacy zip: %s", exc)

    size_mb = DIST_ZIP.stat().st_size / (1024 * 1024)
    logger.info("Built package successfully: %s (%.2f MB)", DIST_ZIP, size_mb)
    return DIST_ZIP


if __name__ == "__main__":
    build_package()
