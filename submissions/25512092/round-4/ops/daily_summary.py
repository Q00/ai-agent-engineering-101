"""Maintenance mode (owner 12/06): every day at 13:00 append one summary line for the last 24 hours to
reports/away_2026-11-30.md and commit that file (the 23:55 job pushes). Runs until <end epoch>.
Line: balance (and change since the previous line), payments, revenue, expired units (cost), outages
(model-desk failures, agent pauses over 12 min, mini app page not answering).
usage: python ops/daily_summary.py <round-4 dir> <end epoch> [--now]   (--now writes one line immediately and exits)"""
import datetime, glob, json, os, re, subprocess, sys, time, urllib.request

R, END = sys.argv[1], float(sys.argv[2])
NOW_ONLY = '--now' in sys.argv
AWAY = os.path.join(R, 'reports', 'away_2026-11-30.md')
STATE = os.path.join(R, 'ops', 'out', 'summary_state.json')
WALLET = '0x943805646864aa174e90c330b795019b16E1D262'
SHOP = 'choo-chu'


def balance():
    body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'eth_getBalance', 'params': [WALLET, 'latest']}).encode()
    req = urllib.request.Request('https://rpc-testnet.maroo.io', data=body,
                                 headers={'content-type': 'application/json', 'user-agent': 'Mozilla/5.0'})
    return int(json.load(urllib.request.urlopen(req, timeout=20))['result'], 16) // 10 ** 15


def sales(lo, hi):
    ours, paid, rev, exp, cost = set(), 0, 0, 0, 0
    for f in sorted(glob.glob(os.path.join(R, 'analysis', 'data', 'ledger-*.jsonl'))):
        for line in open(f, encoding='utf-8'):
            if SHOP not in line and '"settle"' not in line:
                continue
            e = json.loads(line)
            d = e.get('data') or {}
            if e['kind'] == 'supply' and d.get('shop') == SHOP:
                ours.update(d.get('units') or [])
            elif not lo <= e['ts'] < hi:
                continue
            elif e['kind'] == 'settle' and d.get('unit') in ours:
                paid += 1
                rev += d.get('amount', 0)
            elif e['kind'] == 'expire' and d.get('shop') == SHOP:
                exp += len(d.get('units') or [])
                cost += d.get('cost', 0)
    return paid, rev, exp, cost


def kit_lines(lo):
    """agent-kit.log lines carry only HH:MM:SS; dates are assigned backwards from today (a jump back = previous day)."""
    lines = open(os.path.join(R, 'logs', 'agent-kit.log'), encoding='utf-8', errors='replace').read().splitlines()
    day, prev, out = datetime.date.today(), None, []
    for l in reversed(lines):
        m = re.match(r'(\d\d):(\d\d):(\d\d) ', l)
        if not m:
            continue
        s = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
        if prev is not None and s > prev + 3600:
            day -= datetime.timedelta(days=1)
        prev = s
        t = time.mktime(day.timetuple()) + s
        if t < lo:
            break
        out.append((t, l))
    return out[::-1]


def outages(lo, hi):
    L = [(t, l) for t, l in kit_lines(lo) if t < hi]
    runs, cur = [], None
    for t, l in L:
        if 'model call failed' in l:
            cur = [t, t, 1] if cur is None else [cur[0], t, cur[2] + 1]
        elif '[mind]' in l and cur is not None:
            if cur[2] >= 5:
                runs.append(cur)
            cur = None
    if cur is not None and cur[2] >= 5:
        runs.append(cur)
    page = sum(1 for _, l in L if re.search('did not answer|응답하지 않|페이지를 열어', l) and 'model_desk' not in l)
    ts = []
    for line in open(os.path.join(R, 'logs', 'react.jsonl'), encoding='utf-8'):
        try:
            t = json.loads(line).get('ts') or 0
        except ValueError:
            continue
        if lo <= t < hi:
            ts.append(t)
    gaps = [(a, b) for a, b in zip(ts, ts[1:]) if b - a > 720 + 600]   # sleeps go up to 600 s
    hm = lambda t: time.strftime('%H:%M', time.localtime(t))
    parts = []
    if runs:
        parts.append(f"모델 응답 실패 {len(runs)}번(" + ', '.join(f"{hm(a)}~{hm(b)}" for a, b, _ in runs[:4]) + ')')
    if gaps:
        parts.append(f"에이전트 멈춤 {len(gaps)}번(" + ', '.join(f"{hm(a)}~{hm(b)}" for a, b in gaps[:3]) + ')')
    if page:
        parts.append(f"페이지 응답 없음 {page}줄")
    return ', '.join(parts) or '없음'


def write_line(now):
    lo = now - 86400
    try:
        st = json.load(open(STATE, encoding='utf-8'))
    except (OSError, ValueError):
        st = {}
    try:
        b = balance()
        bs = f"{b:,}" + (f" ({b - st['balance']:+,})" if 'balance' in st else '')
        st['balance'] = b
    except Exception as e:
        bs = '조회 실패 ' + type(e).__name__
    paid, rev, exp, cost = sales(lo, now)
    line = (f"- {time.strftime('%m/%d %H:%M', time.localtime(now))} 하루 요약({time.strftime('%m/%d %H:%M', time.localtime(lo))}~): "
            f"잔고 {bs}, 결제 {paid}건, 매출 {rev:,}, 만료 {exp}개(원가 {cost:,}), 장애: {outages(lo, now)}")
    open(AWAY, 'a', encoding='utf-8').write(line + '\n')
    json.dump(st, open(STATE, 'w', encoding='utf-8'))
    print(line, flush=True)
    r = subprocess.run(['git', 'commit', '-q', '-m', 'week-12: daily summary ' + time.strftime('%m/%d', time.localtime(now))
                        + '\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>', '--', 'reports/away_2026-11-30.md'],
                       cwd=R, capture_output=True, text=True)
    print('commit', r.returncode, (r.stderr or r.stdout).strip()[:200], flush=True)


def next_13(now):
    t = time.localtime(now)
    a = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 13, 0, 0, 0, 0, -1))
    return a if a > now else a + 86400


if NOW_ONLY:
    write_line(time.time())
    sys.exit(0)
due = next_13(time.time())
while due < END:
    time.sleep(max(5, min(600, due - time.time())))
    if time.time() >= due:
        try:
            write_line(time.time())
        except Exception as e:
            print('summary error', type(e).__name__, e, flush=True)
        due = next_13(time.time() + 60)
