"""One owner-chat forge, sent only when it is safe, judged only by hashes. Never retries.
usage: forge_job3.py <round-4 dir> <tool> <message file> <not before epoch> <not after epoch>"""
import hashlib, json, re, subprocess, sys, time, urllib.request
from pathlib import Path
R, TOOL, MSG = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
nb, na = float(sys.argv[4]), float(sys.argv[5])
HERE = Path(__file__).resolve().parent
hm = lambda t=None: time.strftime('%H:%M:%S', time.localtime(t))
def say(m): print(hm(), m, flush=True)
def tools():
    key = (R / '.kit' / 'app.key').read_text(encoding='utf-8').strip()
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8800/api/state', headers={'cookie': 'miniapp_access=' + key}), timeout=10).read())
        return set(r.get('app_tools', {}))
    except Exception:
        return set()
def window():
    d = json.load(urllib.request.urlopen(urllib.request.Request('https://market.ourolabs.ai/api/restock', headers={'user-agent': 'x'}), timeout=20))
    return d['open'], d['opens_at'], d['closes_at']
def last_customer():
    H = [json.loads(l) for l in open(R / 'ledger.jsonl', encoding='utf-8') if l.strip()]
    return max((h.get('ts') or 0) for h in H)
def norm(p):
    return p.read_text(encoding='utf-8').replace('\r\n', '\n')
def version():
    m = re.search(r'^version: (\d+)', (R / 'tools' / TOOL / 'permission.yml').read_text(encoding='utf-8'), re.M)
    return int(m.group(1))
seen_close = None
def agent_idle():
    X = [json.loads(l) for l in open(R / 'logs' / 'react.jsonl', encoding='utf-8') if l.strip()][-1:]
    return bool(X) and X[-1].get('action') == 'sleep'
while True:
    if time.time() > na:
        say('GAVE UP: no safe moment before ' + hm(na)); sys.exit(1)
    if time.time() < nb - 600:
        time.sleep(60); continue
    t = tools()
    if not {'app_ref_code', 'app_owner_memo', 'app_forge_spec'} <= t:
        time.sleep(15); continue
    op, oa, ca = window()
    now = time.time()
    if op:
        seen_close = ca
    after = seen_close is not None and now - seen_close >= 300
    gap = (oa - now) / 60
    quiet = now - last_customer()
    if now >= nb and not op and gap >= 12 and quiet >= 180 and after and agent_idle():
        break
    time.sleep(20)
say(f'safe: last window closed {hm(seen_close)}, agent idle, tools ok, next window {hm(oa)} (gap {gap:.1f} min), last customer {quiet / 60:.1f} min ago')
v0 = version()
log = R / 'logs' / 'agent-kit.log'
n0 = len(log.read_text(encoding='utf-8', errors='replace').splitlines())
out = subprocess.run([sys.executable, str(HERE / 'owner_chat.py'), str(R), MSG], capture_output=True, text=True, encoding='utf-8', timeout=200).stdout
say('chat reply: ' + out.strip()[:300])
end = time.time() + 540
res = None
while time.time() < end:
    new = log.read_text(encoding='utf-8', errors='replace').splitlines()[n0:]
    hit = [l for l in new if re.search(r'\[forge\] ' + TOOL + r' v\d+', l)]
    if hit:
        res = hit[-1]; break
    time.sleep(10)
new = log.read_text(encoding='utf-8', errors='replace').splitlines()[n0:]
say('log since order:\n  ' + '\n  '.join(l[:160] for l in new[-25:]))
v1 = version()
say(f'version {v0} -> {v1}; forge line: {res}')
for f in ('logic.py', 'test.py'):
    a, b = norm(R / 'app' / 'ref' / TOOL / f), norm(R / 'tools' / TOOL / f)
    ha, hb = hashlib.sha256(a.encode()).hexdigest()[:16], hashlib.sha256(b.encode()).hexdigest()[:16]
    say(f'{f}: ref {len(a)} {ha} | tool {len(b)} {hb} | ' + ('SAME' if a == b else 'DIFFERENT'))
ok = all(norm(R / 'app' / 'ref' / TOOL / f) == norm(R / 'tools' / TOOL / f) for f in ('logic.py', 'test.py')) and v1 > v0
say('RESULT ' + ('SUCCESS' if ok else 'FAIL'))
FORGE_EPOCH = time.time()
print('FORGE_EPOCH', FORGE_EPOCH, flush=True)
sys.exit(0 if ok else 2)
