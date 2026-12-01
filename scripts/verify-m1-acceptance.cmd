@echo off
chcp 65001 >nul
cd /d "%~dp0.."
".\apps\server\.venv\Scripts\python.exe" "scripts\verify_m1_acceptance.py"
echo.
pause
