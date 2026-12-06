"""Monitor until <end epoch>. Every 60 s:
- a sale of our unit: append time, item, price to reports/sales_log.md (deduplicated by ledger seq) and keep going;
- mini app page not answering for 5 min (a page tool said 'did not answer', or a call waits > 20 s on /api/state) with no page answer since;
- agent stopped (kit process missing, 10 model failures in a row, deferred customer message with no agent activity
  for 30 min) or 3 tool errors in a row: print and exit, which wakes the operator; restart with the same args after.
Each alert fires once: alerts already reported are kept in alert_state.json next to this script. Never prints keys.
usage: alert.py <round-4 dir> <end epoch>"""
import glob, json, os, re, subprocess, sys, time, urllib.request
R, END = sys.argv[1], float(sys.argv[2])
HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, 'alert_state.json')
SALES = os.path.join(R, 'reports', 'sales_log.md')
hm = lambda t: time.strftime('%m/%d %H:%M:%S', time.localtime(t))
st = json.load(open(STATE)) if os.path.exists(STATE) else {'since': time.time(), 'alerted': []}
json.dump(st, open(STATE, 'w'))
SINCE = st['since']
cat = {c['sku']: c['name'] for c in json.load(open(R + '/analysis/data/live_catalog.json', encoding='utf-8'))}
def logged_seqs():
    if not os.path.exists(SALES):
        with open(SALES, 'w', encoding='utf-8') as f:
            f.write('# 판매 기록 (감시 스크립트가 자동 추가)\n\n| 시간 | 품목 | 등급 | 가격 | seq |\n|---|---|---|---|---|\n')
        return set()
    return {int(m) for m in re.findall(r'\| (\d+) \|\s*$', open(SALES, encoding='utf-8').read(), re.M)}
def ours():
    us = set()
    for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl')):
        for l in open(f, encoding='utf-8'):
            e = json.loads(l)
            if e['kind'] == 'supply' and e['data']['shop'] == 'choo-chu':
                us.update(e['data']['units'])
    return us
def kit_alive():
    out = subprocess.run(['powershell', '-NoProfile', '-Command', "Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | ForEach-Object { $_.CommandLine }"], capture_output=True, text=True, encoding='utf-8', errors='replace').stdout
    return 'agent_kit.py' in out
def alert(key, msg, code):
    if key in st['alerted']:
        return
    st['alerted'].append(key); json.dump(st, open(STATE, 'w'))
    print(msg, flush=True); sys.exit(code)
PAGE_TOOLS = ('app_owner_memo', 'app_forge_spec', 'app_ref_code', 'app_clock', 'app_show_card')
def pending_age():
    try:
        key = open(os.path.join(R, '.kit', 'app.key'), encoding='utf-8').read().strip()
        r = json.loads(urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8800/api/state', headers={'cookie': 'miniapp_access=' + key}), timeout=10).read())
        ats = [c['at'] for c in r.get('calls', []) if c.get('kind') == 'tool' and time.time() - c['at'] > 20]
        return min(ats) if ats else None
    except Exception:
        return None
down = [None]
reopened = [0.0]
LOG = os.path.join(R, 'reports', 'away_2026-11-30.md')
us, last_us = ours(), time.time()
while time.time() < END:
    try:
        if time.time() - last_us > 1800:
            us, last_us = ours(), time.time()
        seen = logged_seqs()
        for f in sorted(glob.glob(R + '/analysis/data/ledger-*.jsonl'))[-2:]:
            for l in open(f, encoding='utf-8'):
                if '"settle"' not in l:
                    continue
                e = json.loads(l)
                d = e['data']
                if e['ts'] >= SINCE and d.get('unit') in us and e['seq'] not in seen:
                    with open(SALES, 'a', encoding='utf-8') as g:
                        g.write(f"| {hm(e['ts'])} | {cat.get(d.get('sku'), d.get('sku'))[:30]} | {d.get('grade')} | {d.get('amount'):,} | {e['seq']} |\n")
                    seen.add(e['seq'])
        if not kit_alive():
            alert('kit-missing-%d' % (time.time() // 3600), 'STOPPED: agent kit process missing ' + hm(time.time()), 11)
        tail = open(R + '/logs/agent-kit.log', encoding='utf-8', errors='replace').read().splitlines()[-10:]
        if len(tail) == 10 and all('model call failed' in l for l in tail):
            alert('modelfail-' + tail[-1][:8], 'STOPPED: 10 model call failures in a row, last ' + tail[-1][:120], 12)
        RX = [json.loads(l) for l in open(R + '/logs/react.jsonl', encoding='utf-8') if l.strip()][-80:]
        RX = [r for r in RX if r.get('ts', 0) >= SINCE]
        run = 0
        for r in RX:
            if r.get('action') in ('sleep', 'reply', 'app_owner_memo', 'app_say', 'write_note', 'app_clock'):
                continue
            bad = bool(re.search(r'Traceback|"ok": false, "error"|"error":', str(r.get('observation', ''))[:400]))
            run = run + 1 if bad else 0
            if run >= 3:
                alert('toolerr-%d' % r['ts'], 'TOOL ERRORS: 3 in a row, last %s %s %s' % (hm(r['ts']), r.get('action'), str(r.get('observation'))[:200]), 13)
        pg = [r for r in RX if r.get('action') in PAGE_TOOLS or str(r.get('action', '')).startswith('mesh_')]
        last_ok = max([r['ts'] for r in pg if 'did not answer' not in str(r.get('observation'))] + [0])
        fails = [r['ts'] - 90 for r in pg if 'did not answer' in str(r.get('observation')) and r['ts'] > last_ok]
        pa = pending_age()
        ev = [t for t in fails + ([pa] if pa else []) if t > last_ok]
        if ev:
            down[0] = min(ev) if down[0] is None or down[0] <= last_ok else min(down[0], min(ev))
        elif down[0] is not None and last_ok > down[0]:
            down[0] = None
        if down[0] is not None and down[0] > last_ok and time.time() - down[0] >= 300:
            k = 'reopen-%d' % down[0]
            if k not in st['alerted']:
                st['alerted'].append(k); json.dump(st, open(STATE, 'w'))
                subprocess.run(['powershell', '-NoProfile', '-Command', "Start-Process 'http://127.0.0.1:8800/'"])
                with open(LOG, 'a', encoding='utf-8') as g:
                    g.write('- %s 페이지 응답 없음(%s부터 5분 이상) -> 감시가 8800 페이지를 다시 엶.' % (hm(time.time()), hm(down[0])) + chr(10))
                reopened[0] = time.time()
            elif time.time() - reopened[0] > 180:
                alert('page-%d' % down[0], 'PAGE DOWN: reopened the 8800 page but it is still not answering since %s' % hm(down[0]), 15)
        H = [json.loads(l) for l in open(R + '/ledger.jsonl', encoding='utf-8') if l.strip()][-50:]
        last_act = max([r.get('ts', 0) for r in RX] + [SINCE])
        stuck = [h for h in H if h.get('result', '').startswith('defer') and h['ts'] >= SINCE and time.time() - h['ts'] > 1800 and last_act < h['ts']]
        if stuck:
            alert('stuck-%d' % stuck[0]['ts'], 'STOPPED: deferred customer message at %s with no agent activity for 30+ min' % hm(stuck[0]['ts']), 14)
    except SystemExit:
        raise
    except Exception:
        pass
    time.sleep(60)
print('monitor window ended', hm(time.time()))
