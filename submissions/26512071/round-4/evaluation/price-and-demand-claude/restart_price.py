"""Controlled restart: kill only the exact verified live generation (pid+birth), keep tunnel, spawn new launcher."""
import json, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'evaluation/public-recovery-claude'))
import transport
OUT = Path(__file__).resolve().parents[1]/'forum-engagement-claude'
old = json.loads((OUT/'generation.json').read_text(encoding='utf-8'))
LAUNCHER = int(sys.argv[1])
rec = {'at': time.strftime('%Y-%m-%d %H:%M:%S')}
b, cmd = transport.process_birth(old['pid']); rec['old_child'] = {'pid': old['pid'], 'birth': b, 'expected': old['created'], 'cmd': cmd}
assert b is not None and abs(b - old['created']) < 0.01 and 'activate.py' in cmd, rec
lb, lcmd = transport.process_birth(LAUNCHER); rec['old_launcher'] = {'pid': LAUNCHER, 'birth': lb, 'cmd': lcmd}
assert lb is not None and abs(lb-float(sys.argv[3]))<0.01 and 'forum-engagement-claude' in lcmd and 'activate.py' in lcmd, rec
tb, _ = transport.process_birth(old['tunnel_pid']); rec['tunnel_before'] = {'pid': old['tunnel_pid'], 'birth': tb}
assert tb is not None and abs(tb - old['tunnel_birth']) < 0.01, rec
rec['kill'] = [subprocess.run(['taskkill', '/T', '/F', '/PID', str(p)], capture_output=True, text=True).returncode for p in (LAUNCHER, old['pid'])]
time.sleep(3)
rec['old_alive'] = transport.process_birth(old['pid'])[0] is not None
rec['tunnel_same_birth'] = abs((transport.process_birth(old['tunnel_pid'])[0] or 0) - old['tunnel_birth']) < 0.01
assert not rec['old_alive'] and rec['tunnel_same_birth'], rec
rec['spawn'] = transport.spawn_detached('cmd.exe /c "' + str(OUT/'run_runtime.cmd') + '"', ROOT)
(Path(__file__).resolve().parent/sys.argv[2]).write_text(json.dumps(rec, indent=1), encoding='utf-8'); print(json.dumps(rec))
