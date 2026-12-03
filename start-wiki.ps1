$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "[CK3 Wiki] Starting Python sync API on http://127.0.0.1:8765 ..." -ForegroundColor Yellow
$apiJob = Start-Process -FilePath "python" -ArgumentList "`"$root\backend\server.py`"" -PassThru -WindowStyle Minimized

Write-Host "[CK3 Wiki] Warming Skill analyzer cache in background ..." -ForegroundColor Cyan
Start-Process -FilePath "python" -ArgumentList "`"$root\local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py`" --warm-cache" -WindowStyle Hidden

try {
    Write-Host "[CK3 Wiki] Starting Vite React Wiki on http://localhost:5173 ..." -ForegroundColor Green
    Push-Location "$root\frontend"
    npm run dev
} finally {
    Pop-Location
    if ($apiJob -and !$apiJob.HasExited) {
        Stop-Process -Id $apiJob.Id -Force -ErrorAction SilentlyContinue
    }
}
