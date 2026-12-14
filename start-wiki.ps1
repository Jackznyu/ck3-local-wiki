param([switch]$NoBrowser)

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUNBUFFERED = "1"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "[CK3 Wiki] Starting Python sync API on http://127.0.0.1:8765 ..." -ForegroundColor Yellow
$apiProc = Start-Process -FilePath "python" -ArgumentList "`"$root\backend\server.py`"" -PassThru -NoNewWindow

Write-Host "[CK3 Wiki] Warming Skill analyzer cache in background ..." -ForegroundColor Cyan
$cacheProc = Start-Process -FilePath "python" -ArgumentList "`"$root\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py`" --warm-cache" -PassThru -NoNewWindow

if (-not $NoBrowser) {
    Write-Host "[CK3 Wiki] Opening browser http://localhost:5173 in 2 seconds ..." -ForegroundColor DarkCyan
    Start-Process -FilePath "cmd.exe" -ArgumentList "/c timeout /t 2 /nobreak >nul && start http://localhost:5173" -NoNewWindow | Out-Null
}

try {
    Write-Host "[CK3 Wiki] Starting Vite React Wiki on http://localhost:5173 ..." -ForegroundColor Green
    Write-Host "[CK3 Wiki] Press Ctrl+C to stop both frontend & backend." -ForegroundColor DarkGray
    Push-Location "$root\frontend"
    npm run dev
} finally {
    Pop-Location
    foreach ($p in @($apiProc, $cacheProc)) {
        if ($p -and !$p.HasExited) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
    }
}
