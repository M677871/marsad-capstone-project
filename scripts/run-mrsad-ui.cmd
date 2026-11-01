@echo off
rem Local development: the Mrsad UI on http://localhost:5174 (run.md).
rem start.sh opens this in its own window; it can also be double-clicked. Stop it with Ctrl+C.
title Mrsad dev - Mrsad UI :5174
cd /d "%~dp0..\marsad\frontend"
call npm run dev
echo.
echo The Mrsad UI has stopped.
pause
