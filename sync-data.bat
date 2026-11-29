@echo off
chcp 65001 >nul
setlocal
set "ROOT=%~dp0"

echo [CK3 Wiki] Syncing latest CK3 game files and assets...
python "%ROOT%backend\build_wiki.py"

echo.
echo [CK3 Wiki] Done! Press any key to close.
pause >nul
endlocal
