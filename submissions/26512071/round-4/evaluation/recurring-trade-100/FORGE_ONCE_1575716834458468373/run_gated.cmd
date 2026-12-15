@echo off
rem PARENT-ONLY gated actor launch (spawned by parent_restart.py replace). Clean Python env: PYTHONPATH=ROOT;KIT only.
setlocal
cd /d "C:\Users\qkrgk\Projects\agent-course-round4\submissions\26512071\round-4"
set "PYTHONPATH=C:\Users\qkrgk\Projects\agent-course-round4\submissions\26512071\round-4;C:\Users\qkrgk\Projects\agent-course-round4\scripts\round4"
set PYTHONHOME=
set PYTHONSTARTUP=
set PYTHONUSERBASE=
set PYTHONINSPECT=
set "PYTHONNOUSERSITE=1"
set "PYTHONUNBUFFERED=1"
".venv\Scripts\python.exe" -s -u "evaluation\recurring-trade-100\FORGE_ONCE_1575716834458468373\launch_gated.py" --run >> "evaluation\recurring-trade-100\FORGE_ONCE_1575716834458468373\logs\runtime-gated.log" 2>&1
