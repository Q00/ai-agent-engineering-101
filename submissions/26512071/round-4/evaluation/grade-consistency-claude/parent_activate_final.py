"""Parent deployment only: activate tested Claude-authored bytes, preserve the owned tunnel."""
import hashlib, json, subprocess, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'evaluation/public-recovery-claude'))
import transport
CHAIN = {29792: 1795615331.0204, 47344: 1795615331.2575, 18844: 1795615331.2671}
TUNNEL = (51876, 1795607309.4915)
rec = {'source_sha256': hashlib.sha256((ROOT / 'customer_desk.py').read_bytes()).hexdigest(), 'stopping': []}
for pid, birth in CHAIN.items():
    actual, command = transport.process_birth(pid)
    assert actual is not None and abs(actual - birth) < .02, (pid, actual)
    assert 'ai-led-design-claude' in command and ('activate.py' in command or 'run_runtime.cmd' in command), (pid, command)
    rec['stopping'].append({'pid': pid, 'birth': actual})
actual, _ = transport.process_birth(TUNNEL[0])
assert actual is not None and abs(actual - TUNNEL[1]) < .02
for pid, birth in CHAIN.items():
    actual, _ = transport.process_birth(pid)
    if actual is not None:
        assert abs(actual - birth) < .02
        subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True, check=False)
time.sleep(2)
assert all(transport.process_birth(pid)[0] is None for pid in CHAIN)
actual, _ = transport.process_birth(TUNNEL[0])
assert actual is not None and abs(actual - TUNNEL[1]) < .02
rec['launcher'] = transport.spawn_detached('cmd.exe /c "' + str(ROOT / 'evaluation/ai-led-design-claude/run_runtime.cmd') + '"', ROOT)
rec['tunnel_unchanged'] = True
(OUT / 'parent-activation-final.json').write_text(json.dumps(rec, indent=2), encoding='utf-8')
print(json.dumps(rec))
