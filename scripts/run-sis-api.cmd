@echo off
title Mrsad dev - SIS API :4000
cd /d "%~dp0..\SIS\backend_sis"
call npm run dev
echo.
echo The SIS API has stopped.
pause
