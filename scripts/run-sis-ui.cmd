@echo off
title Marsad dev - SIS UI :5173
cd /d "%~dp0..\SIS\frontend_sis"
call npm run dev
echo.
echo The SIS UI has stopped.
pause
