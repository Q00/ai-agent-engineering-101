"""Scheduler boundary (ROLLING_SALE_20261202, owner chat 2026-12-02): ordinary code, fixed isolated project
interpreter, no agent tokens. One renewer tick: re-lists sellable units / renews the v2 sale activation when needed."""
from pathlib import Path
import os, subprocess, sys
PY = Path('C:/Users/qkrgk/Projects/agent-course-round4/submissions/26512071/round-4/.venv/Scripts/python.exe')
W = Path('C:/Users/qkrgk/AppData/Local/hermes/operational-approvals/round4_rolling_sale_v1')
env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('PYTHON', '__PYVENV'))}
env['PYTHONNOUSERSITE'] = '1'
# r48 (owner "맨날 고치라고 했는데"): detached, so a 10-20 min re-price is not killed at 300 s; renew.py's own pid-checked
# RENEW.lock prevents overlapping runs. Output goes to renew_log.jsonl (and renew_detached.log for crashes).
log = open(W / 'renew_detached.log', 'ab')
subprocess.Popen([str(PY), '-X', 'utf8', '-s', str(W / 'renew.py'), 'renew'], cwd=W, env=env, stdin=subprocess.DEVNULL,
                 stdout=log, stderr=log, close_fds=True,
                 creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
raise SystemExit(0)
