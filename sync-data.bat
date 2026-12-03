@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0"

echo [CK3 Wiki] Syncing latest CK3 game files and assets...
python "%ROOT%backend\build_wiki.py"

echo [CK3 Wiki] Warming Skill analyzer cache...
python "%ROOT%local_skills\ck3-tall-analyzer\scripts\ck3_tall_analyzer.py" --warm-cache

echo.
echo [CK3 Wiki] Done! Press any key to close.
pause >nul
endlocal
