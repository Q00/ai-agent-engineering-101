"""Finite no-agent cron launcher. No market reads or decisions here; bound the owned consumer tree.
The child is capped at 480 seconds plus <=30 seconds cleanup. Keep uncertain outcomes latched.
Clean interpreter: scheduled as `<project .venv python3.12> -I CONTINUOUS_BUY_LAUNCH.py`; refuses any other
interpreter, and runs the consumer with `-I` and an environment stripped of inherited PYTHON* variables so a
scheduler-inherited PYTHONPATH/PYTHONHOME/sitecustomize cannot reach the launcher, consumer or window child.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
HERE = Path(__file__).resolve().parent
TIMEOUT_S = 480
PYTHON = HERE.parents[2] / '.venv' / 'Scripts' / 'python.exe'

def command():
    return [sys.executable, '-I', str(HERE / 'continuous_owner_buy.py'), '--run']

def clean_env():
    return {k: v for k, v in os.environ.items() if not k.upper().startswith(('PYTHON', '__PYVENV'))}

def interpreter_problem():
    if sys.version_info[:2] != (3, 12):
        return 'interpreter_not_python312'
    if os.path.normcase(os.path.abspath(sys.executable)) != os.path.normcase(str(PYTHON)):
        return 'interpreter_not_project_venv'
    if not sys.flags.isolated:
        return 'launcher_not_isolated'
    return None

def latch():
    state = HERE / 'CONTINUOUS_BUY_STATE'
    state.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(state / 'LATCH.json'), os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    except FileExistsError:
        return
    with os.fdopen(fd, 'w') as f:
        json.dump({'reason': 'launcher_timeout_uncertain_parent_reconcile'}, f)
        f.flush()
        os.fsync(f.fileno())

def supervise(argv=None, timeout=TIMEOUT_S):
    p = subprocess.Popen(argv or command(), cwd=HERE, env=clean_env(), stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        latch()
        try:
            subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=20, check=True)
            p.communicate(timeout=10)
            cleanup = 'owned_tree_terminated'
        except (OSError, subprocess.SubprocessError):
            cleanup = 'cleanup_unverified_manual_stop_required'
        return 3, json.dumps({'state': 'BLOCKED', 'reason': 'launcher_timeout_uncertain',
                              'latched': True, 'cleanup': cleanup, 'pid': p.pid}) + '\n'
    text = out.decode('utf-8', 'replace')
    # Forward only the consumer's schema-filtered business receipt; no tracebacks, secrets or startup notices.
    if not text.strip() and p.returncode == 0:
        return 0, ''
    try:
        rows = [json.loads(x) for x in text.splitlines() if x.strip()]
        if len(rows) != 1 or rows[0].get('state') not in ('BLOCKED', 'PAID_HOLD_RECEIPT'):
            raise ValueError('stdout_contract')
    except (ValueError, AttributeError):
        return 2, json.dumps({'state': 'BLOCKED', 'reason': 'consumer_exit_or_output_invalid',
                              'exit_code': p.returncode}) + '\n'
    return p.returncode, text

def main():
    bad = interpreter_problem()
    if bad:
        print(json.dumps({'state': 'BLOCKED', 'reason': bad}))
        return 2
    rc, out = supervise()
    if out:
        print(out, end='')
    return rc

if __name__ == '__main__':
    sys.exit(main())
