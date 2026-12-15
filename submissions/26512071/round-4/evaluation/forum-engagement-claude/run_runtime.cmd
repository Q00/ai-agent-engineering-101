@echo off
rem Detached launch of the forum-engagement generation (reuses public-recovery tunnel.json URL).
cd /d "%~dp0..\.."
set PYTHONUNBUFFERED=1
".venv\Scripts\python.exe" -u "evaluation\forum-engagement-claude\activate.py" >> "evaluation\forum-engagement-claude\runtime.log" 2>&1
