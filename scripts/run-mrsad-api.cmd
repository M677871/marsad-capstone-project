@echo off
title Mrsad dev - Mrsad API :8000
cd /d "%~dp0..\marsad\backend"
if not exist ".venv\Scripts\python.exe" (
  echo marsad\backend\.venv is missing. Build it as README.md describes, First-time setup, step 3.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m uvicorn app.main:app --port 8000
echo.
echo The Mrsad API has stopped.
pause
