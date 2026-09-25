# Write short paste-friendly Render env files from temp/douyin_cookies.txt
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$cookiePath = Join-Path $root "temp\douyin_cookies.txt"
if (-not (Test-Path $cookiePath)) {
    Write-Error "Thieu file cookies. Chay scripts\export_douyin_cookies.ps1 truoc."
}

$outDir = Join-Path $root "temp\render_cookie_env"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
Get-ChildItem $outDir -File -ErrorAction SilentlyContinue | Remove-Item -Force

$raw = [IO.File]::ReadAllBytes($cookiePath)
$ms = New-Object IO.MemoryStream
$gz = New-Object IO.Compression.GzipStream($ms, [IO.Compression.CompressionMode]::Compress)
$gz.Write($raw, 0, $raw.Length)
$gz.Close()
$gzB64 = [Convert]::ToBase64String($ms.ToArray())

$gzFile = Join-Path $outDir "DOUYIN_COOKIES_GZ_B64.txt"
[IO.File]::WriteAllText($gzFile, $gzB64)

$b64 = [Convert]::ToBase64String($raw)
$chunkSize = 2300
$part = 1
for ($i = 0; $i -lt $b64.Length; $i += $chunkSize) {
    $len = [Math]::Min($chunkSize, $b64.Length - $i)
    $chunk = $b64.Substring($i, $len)
    $name = "DOUYIN_COOKIES_B64_$part.txt"
    [IO.File]::WriteAllText((Join-Path $outDir $name), $chunk)
    $part++
}

$lines = @(
    "CACH A (1 bien, ngan ~4k):",
    "  Mo DOUYIN_COOKIES_GZ_B64.txt -> Ctrl+A Ctrl+C",
    "  Render Key = DOUYIN_COOKIES_GZ_B64 , Value = paste",
    "  Xoa DOUYIN_COOKIES_B64 cu neu dang sai",
    "  Save Changes",
    "",
    "CACH B (nhieu bien ngan neu A bi cat):",
    "  Mo DOUYIN_COOKIES_B64_1.txt, _2.txt, ... tung file",
    "  Key = DOUYIN_COOKIES_B64_1 / _2 / ...",
    "  Xoa DOUYIN_COOKIES_B64 va DOUYIN_COOKIES_GZ_B64",
    "  Save Changes",
    "",
    "Khong commit folder nay. Khong gui noi dung file cho ai."
)
[IO.File]::WriteAllLines((Join-Path $outDir "README.txt"), $lines)

Write-Host "Da tao file trong: $outDir"
Write-Host ("GZ length: {0} | plain B64 parts: {1}" -f $gzB64.Length, ($part - 1))
Invoke-Item $outDir
