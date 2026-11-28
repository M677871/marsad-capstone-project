@echo off
title Marsad dev - Marsad UI :5174
cd /d "%~dp0..\marsad\frontend"
call npm run dev
echo.
echo The Marsad UI has stopped.
pause
