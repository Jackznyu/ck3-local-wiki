@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0"

echo [CK3 Wiki] Starting Python sync API on http://127.0.0.1:8765 ...
start "CK3-Wiki-API" /min cmd /c "python ""%ROOT%backend\server.py"""

echo [CK3 Wiki] Warming Skill analyzer cache in background ...
start "CK3-Skill-Cache" /min cmd /c "python ""%ROOT%local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py"" --warm-cache"

echo [CK3 Wiki] Opening browser http://localhost:5173 in 2 seconds ...
start "" /b cmd /c "timeout /t 2 /nobreak >nul && start http://localhost:5173"

echo [CK3 Wiki] Starting Vite React Wiki on http://localhost:5173 ...
echo [CK3 Wiki] Press Ctrl+C to stop.
pushd "%ROOT%frontend"
call npm run dev
popd

taskkill /fi "WINDOWTITLE eq CK3-Wiki-API*" /f >nul 2>&1
endlocal
