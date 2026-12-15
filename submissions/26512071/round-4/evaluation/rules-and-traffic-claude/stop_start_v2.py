"""Replace the actor: exact PID+birth stop of the 21:32 generation, WMI-detached relaunch on the same tunnel."""
import json, subprocess, sys, time
from pathlib import Path
OUT = Path(__file__).resolve().parent; ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT/'evaluation/public-recovery-claude'))
import transport
EXPECT = {57412: 1795611858.2448}
TUNNEL = (51876, 1795607309.4915)
rec = {'at': time.strftime('%H:%M:%S')}
b, cmd = transport.process_birth(57412)
norm = (cmd or '').replace(chr(92), '/').strip().strip(chr(34)).strip()
assert b is not None and abs(b - EXPECT[57412]) < 0.01 and 'ai-led-design-claude/activate.py' in norm, (b, cmd)
chain = []
for pid in (36900, 1624, 57412):
    pb, pc = transport.process_birth(pid)
    if pb is not None and 'activate.py' in pc or (pc and 'run_runtime.cmd' in pc):
        chain.append({'pid': pid, 'birth': pb, 'cmd': pc[-80:]})
rec['stopping'] = chain
for c in chain:  # re-verify birth immediately before each exact-PID kill (no image-name kill)
    if transport.process_birth(c['pid'])[0] == c['birth']:
        rec.setdefault('taskkill', []).append(subprocess.run(['taskkill', '/PID', str(c['pid']), '/T', '/F'],
                                                             capture_output=True, text=True).returncode)
time.sleep(3)
rec['old_alive'] = transport.process_birth(57412)[0] is not None
rec['tunnel_same_birth'] = abs((transport.process_birth(TUNNEL[0])[0] or 0) - TUNNEL[1]) < 0.01
assert not rec['old_alive'] and rec['tunnel_same_birth'], rec
r = transport.spawn_detached('cmd.exe /c "' + str(ROOT/'evaluation/ai-led-design-claude/run_runtime.cmd') + '"', ROOT)
rec['launcher'] = r
print(json.dumps(rec)); (OUT/'stop-and-start-v2.json').write_text(json.dumps(rec, indent=1), encoding='utf-8')
