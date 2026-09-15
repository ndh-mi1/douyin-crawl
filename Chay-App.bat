@echo off
chcp 65001 >nul
title douyintrans - Windows Desktop App
cd /d "%~dp0"

:: 1. Tự động nạp thư mục bin/ (chứa ffmpeg.exe & ffprobe.exe) vào PATH
if exist "%~dp0bin" (
    set "PATH=%~dp0bin;%PATH%"
)

echo ===================================================================
echo   DOUYINTRANS - UNIFIED VIDEO PIPELINE (WINDOWS APP)
echo   Chay tren may ban - Khong cho hang doi - Video luu may cuc bo
echo ===================================================================
echo.

:: 2. Kiểm tra môi trường Python
set "PYTHON_CMD="

if exist "%~dp0runtime\python.exe" (
    set "PYTHON_CMD=%~dp0runtime\python.exe"
    goto :START_APP
)

where python >nul 2>&1
if %ERRORLEVEL% equ 0 (
    set "PYTHON_CMD=python"
    goto :START_APP
)

where py >nul 2>&1
if %ERRORLEVEL% equ 0 (
    set "PYTHON_CMD=py -3"
    goto :START_APP
)

:: 3. Tự động thiết lập Python ngầm nếu máy chưa có (Zero Setup)
echo [THONG BAO] Phat hien may ban chua cai san Python.
echo Dang tu dong thiet lap moi truong (chi can chay 1 lan duy nhat)...
echo Vui long cho trong giay lat...
echo.

powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "try { winget install Python.Python.3.11 --silent --accept-package-agreements --accept-source-agreements } catch { Write-Host 'Winget khong kha dung.' }"

where python >nul 2>&1
if %ERRORLEVEL% equ 0 (
    set "PYTHON_CMD=python"
    goto :START_APP
)

echo [LOI] Khong the tu dong khoi tao Python. 
echo Vui long cai dat Python 3.10+ tu https://www.python.org/ hoac lien he ho tro.
pause
exit /b 1

:START_APP
:: 4. Kiem tra thu vien phu thuoc (tu dong cai dat neu chua co)
%PYTHON_CMD% -c "import fastapi, uvicorn, faster_whisper, edge_tts" >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [*] Dang kiem tra va cai dat thu vien phu thuoc (chi can chay 1 lan)...
    %PYTHON_CMD% -m pip install -r requirements.txt
    if %ERRORLEVEL% neq 0 (
        echo [CANH BAO] Cai dat thu vien that bai. Vui long kiem tra ket noi Internet va thu lai.
        pause
        exit /b 1
    )
)

echo [*] Dang khoi dong may chu Web UI tai: http://127.0.0.1:8765
echo [*] Vui long giu cua so nay mo trong suot qua trinh su dung...
echo.

:: Tự động mở trình duyệt sau 2 giây
start "" powershell -NoProfile -Command "Start-Sleep -Seconds 2; Start-Process 'http://127.0.0.1:8765/dich-le'"

:: Chạy webui (ưu tiên file bytecode .pyc bảo mật)
if exist "%~dp0webui.pyc" (
    %PYTHON_CMD% "%~dp0webui.pyc" --port 8765
) else (
    %PYTHON_CMD% "%~dp0webui.py" --port 8765
)
if %ERRORLEVEL% neq 0 (
    echo.
    echo [THONG BAO] Ung dung da dung. Nhan phim bat ky de thoat.
    pause >nul
)
