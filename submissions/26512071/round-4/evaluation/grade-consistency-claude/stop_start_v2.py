"""Replace the actor with the grade-projection v2 source: exact PID+birth stop, WMI-detached relaunch, same tunnel."""
import hashlib, json, subprocess, sys, time
from pathlib import Path
OUT = Path(__file__).resolve().parent; ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT/'evaluation/public-recovery-claude'))
import transport
CHAIN = {30696: 1795614813.3592, 28088: 1795614813.5237, 67000: 1795614813.5336}
TUNNEL = (51876, 1795607309.4915)
rec = {'at': time.strftime('%H:%M:%S'),
       'customer_desk_sha256': hashlib.sha256((ROOT/'customer_desk.py').read_bytes()).hexdigest()}
for pid, birth in CHAIN.items():
    b, cmd = transport.process_birth(pid)
    assert b is not None and abs(b - birth) < 0.01 and ('activate.py' in cmd or 'run_runtime.cmd' in cmd), (pid, b, cmd)
rec['stopping'] = [{'pid': p, 'birth': b} for p, b in CHAIN.items()]
for pid, birth in CHAIN.items():   # re-verify birth immediately before each exact-PID kill (no image-name kill)
    b = transport.process_birth(pid)[0]
    if b is not None and abs(b - birth) < 0.01:
        rec.setdefault('taskkill', []).append(subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'],
                                                             capture_output=True, text=True).returncode)
time.sleep(3)
rec['old_alive'] = [p for p in CHAIN if transport.process_birth(p)[0] is not None]
rec['tunnel_same_birth'] = abs((transport.process_birth(TUNNEL[0])[0] or 0) - TUNNEL[1]) < 0.01
assert not rec['old_alive'] and rec['tunnel_same_birth'], rec
rec['launcher'] = transport.spawn_detached('cmd.exe /c "' + str(ROOT/'evaluation/ai-led-design-claude/run_runtime.cmd') + '"', ROOT)
print(json.dumps(rec)); (OUT/'stop-and-start-v2.json').write_text(json.dumps(rec, indent=1), encoding='utf-8')
