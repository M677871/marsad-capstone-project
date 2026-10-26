@echo off
rem Local development: the Mock SIS API on http://localhost:4000 (run.md).
rem start.sh opens this in its own window; it can also be double-clicked. Stop it with Ctrl+C.
title Mrsad dev - SIS API :4000
cd /d "%~dp0..\SIS\backend_sis"
call npm run dev
echo.
echo The SIS API has stopped.
pause
