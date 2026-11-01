@echo off
rem Local development: the Mock SIS UI and hosted sign-in page on http://localhost:5173 (run.md).
rem start.sh opens this in its own window; it can also be double-clicked. Stop it with Ctrl+C.
title Mrsad dev - SIS UI :5173
cd /d "%~dp0..\SIS\frontend_sis"
call npm run dev
echo.
echo The SIS UI has stopped.
pause
