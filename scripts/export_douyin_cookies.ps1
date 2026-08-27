# Export Douyin cookies from Edge -> temp/douyin_cookies.txt for yt-dlp.
# Edge/Chrome often lock cookie DB; prefer a Netscape cookies file.
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path (Join-Path $Root "webui.py"))) {
    $Root = "D:\project\douyin"
}
Set-Location $Root

$tempDir = Join-Path $Root "temp"
New-Item -ItemType Directory -Force -Path $tempDir | Out-Null
$outCookies = Join-Path $tempDir "douyin_cookies.txt"

Write-Host ""
Write-Host "VI Dub - export cookies Douyin (Edge)"
Write-Host "Buoc A: Mo Edge, dang nhap https://www.douyin.com"
Write-Host "Buoc B: Dong HET Edge (Task Manager: khong con msedge.exe)"
Write-Host ""

$edgeLeft = Get-Process -Name "msedge" -ErrorAction SilentlyContinue
if ($edgeLeft) {
    Write-Host "Phat hien Edge dang chay. Thu dong process msedge..."
    Get-Process -Name "msedge" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
}

$pythonCmd = $null
foreach ($name in @("python", "py")) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) {
        $pythonCmd = $cmd
        break
    }
}
if (-not $pythonCmd) {
    Write-Host "Khong tim thay Python."
    exit 1
}

# yt-dlp: read browser cookies + write Netscape file (no download).
$ytArgs = @(
    "-m", "yt_dlp",
    "--cookies-from-browser", "edge",
    "--cookies", $outCookies,
    "--skip-download",
    "--no-playlist",
    "https://www.douyin.com/"
)
if ($pythonCmd.Name -eq "py.exe" -or $pythonCmd.Name -eq "py") {
    $ytArgs = @("-3") + $ytArgs
}

Write-Host "Dang export cookies -> $outCookies"
& $pythonCmd.Source @ytArgs
$code = $LASTEXITCODE

$okFile = $false
if (Test-Path $outCookies) {
    if ((Get-Item $outCookies).Length -ge 50) {
        $okFile = $true
    }
}

if (($code -ne 0) -or (-not $okFile)) {
    Write-Host ""
    Write-Host "Export tu Edge that bai (thuong do Edge khoa/ma hoa cookie DB)."
    Write-Host "Lam thu cong:"
    Write-Host "  - Cai extension Get cookies.txt LOCALLY tren Edge"
    Write-Host "  - Mo https://www.douyin.com (da dang nhap) roi Export"
    Write-Host "  - Luu file thanh: $outCookies"
    Write-Host "Roi F5 UI / chay lai ingest."
    exit 2
}

Write-Host ""
Write-Host "OK: da co $outCookies"
Write-Host "Mo lai VI Dub / webui - se tu dung file nay."
exit 0
