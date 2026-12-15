@echo off
rem Parent-continuable launch of the recovered shop runtime (reuses tunnel.json URL).
cd /d "%~dp0..\.."
set PYTHONUNBUFFERED=1
".venv\Scripts\python.exe" -u "evaluation\public-recovery-claude\activate.py" >> "evaluation\public-recovery-claude\runtime.log" 2>&1
