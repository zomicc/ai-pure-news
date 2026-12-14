@echo off
echo ===== %date% %time% ===== >> "%~dp0out\last-run.log"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_briefing.ps1" >> "%~dp0out\last-run.log" 2>&1
