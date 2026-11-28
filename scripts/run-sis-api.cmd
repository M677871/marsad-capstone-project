@echo off
title Marsad dev - SIS API :4000
cd /d "%~dp0..\SIS\backend_sis"
rem Plain node, not "npm run dev": on Windows node --watch also reacts to a file merely being
rem read (its last-access time changes), so it restarted the SIS during the first login.
call npm start
echo.
echo The SIS API has stopped.
pause
