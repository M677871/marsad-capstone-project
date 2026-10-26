@echo off
rem Local development: the Mrsad API on http://localhost:8000 (run.md). Start the SIS API first:
rem Mrsad syncs from it at startup.
rem It runs with the project's virtual environment, never the global Python, which lacks mrsad_ml
rem and the other packages. One process only: live sessions are held in its memory.
rem start.sh opens this in its own window; it can also be double-clicked. Stop it with Ctrl+C.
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
