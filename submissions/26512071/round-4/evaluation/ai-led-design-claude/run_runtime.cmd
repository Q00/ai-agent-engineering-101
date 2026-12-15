@echo off
rem Detached launch of the AI-led customer desk generation (reuses public-recovery tunnel.json URL).
cd /d "%~dp0..\.."
set PYTHONUNBUFFERED=1
".venv\Scripts\python.exe" -u "evaluation\ai-led-design-claude\activate.py" >> "evaluation\ai-led-design-claude\runtime.log" 2>&1
