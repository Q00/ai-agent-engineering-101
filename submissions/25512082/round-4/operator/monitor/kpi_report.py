"""2-hour sales KPI report to the terminal (live.log/events.log only). User order 12/07 03:4x.
Counts since START: customer inquiries (talk.jsonl rows), targeted offers (offers_sent.jsonl), confirmed purchases
(checkout_offer calls that returned a checkout_jwt), internal-error misses (missed.jsonl), official settles and realized
net profit (ledger settles of quick_shelf: amount - shop_fee - unit cost - 205 buy gas)."""
import datetime as dt, json, subprocess, time
from pathlib import Path
OPS = Path('/home/user/student/AX/ai-agent-engineering-101-round4/submissions/25512082/round-4')
DIR = Path(__file__).parent
START = dt.datetime(2026, 12, 7, 2, 5).timestamp()      # note rules applied
BASE_SEQ = 100500
SHOPS = {'quick_shelf', 'https://foot-coast-meter-sodium.trycloudflare.com'}
COST = {'u-66b2ba910464': 6412, 'u-9d491f8f79ba': 10785, 'u-63d02a05e023': 5897, 'u-57049c3b484e': 8734, 'u-e2e24d8edf65': 9923}


def jl(p):
    out = []
    if p.exists():
        for l in p.read_text(errors='ignore').splitlines():
            try: out.append(json.loads(l))
            except ValueError: pass
    return out


def get(path):
    return json.loads(subprocess.run(['curl', '-s', '-m', '30', 'https://market.ourolabs.ai' + path], capture_output=True, text=True).stdout)


def report(since, label):
    talk = [r for r in jl(OPS / 'logs/talk.jsonl') if r.get('ts', 0) >= since]
    busy = sum('잠시 바빠서' in str(r.get('reply', '')) for r in talk)
    offers = [r for r in jl(DIR / 'offers_sent.jsonl') if r.get('at', 0) >= since]
    react = [r for r in jl(OPS / 'logs/react.jsonl') if r.get('ts', 0) >= since]
    issued = [r for r in react if r.get('action') in ('checkout_offer', 'expiry_discount') and 'checkout_jwt' in str(r.get('observation', ''))]
    missed = [r for r in jl(DIR / 'missed.jsonl') if r.get('at', 0) >= since]
    seq, settles = BASE_SEQ, []
    while True:
        page = get(f'/api/ledger?after={seq}')
        settles += [e for e in page if e['kind'] == 'settle' and e['data'].get('shop') in SHOPS and e['ts'] >= since]
        if len(page) < 500: break
        seq = page[-1]['seq']
    net = 0
    for e in settles:
        d = e['data']
        net += d.get('amount', 0) - (d.get('shop_fee') or round(d.get('amount', 0) * 0.01 + 210)) - COST.get(d.get('unit'), d.get('cost', 0)) - 205
    line = (f"[{dt.datetime.now():%m/%d %H:%M:%S}] 판매 지표({label}) | 고객 문의 {len(talk)}건(시간초과 {busy}) · 맞춤 제안 {len(offers)}건 · "
            f"구매 확정(결제서 발급) {len(issued)}건 · 내부 오류로 놓친 거래 {len(missed)}건 · 정산 {len(settles)}건 · 실현 순이익 {net:,.0f}")
    for p in ('live.log', 'events.log'):
        with (DIR / p).open('a') as f: f.write(line + '\n')
    return line


if __name__ == '__main__':
    last = time.time() - 7200
    while True:
        now = dt.datetime.now()
        target = now.replace(minute=15, second=0, microsecond=0)
        if target.hour % 2 or target <= now:
            target += dt.timedelta(hours=1 if target.hour % 2 else 2)
            if target.hour % 2: target += dt.timedelta(hours=1)
        time.sleep(max(1, (target - dt.datetime.now()).total_seconds()))
        try:
            print(report(time.time() - 7200, '최근 2시간'), flush=True)
            print(report(START, '02:05 이후 누적'), flush=True)
        except Exception as e:
            print('kpi error', type(e).__name__, e, flush=True)
