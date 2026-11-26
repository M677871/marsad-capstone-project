@echo off
title Mrsad dev - Mrsad UI :5174
cd /d "%~dp0..\marsad\frontend"
call npm run dev
echo.
echo The Mrsad UI has stopped.
pause
