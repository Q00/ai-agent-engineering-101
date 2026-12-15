"""30분 미입금 예약 감시 (v20 reservation-state.json 기준, 2026-12-11 사용자 승인)
- 결제서 발급(checkout-vault issued_at, 단위별 최신) 후 30분이 지나도 원장 정산이 없는 예약을 찾아
  holds_30m.jsonl 에 손님 이름·단위·상품·가격·발급 시각·결제서 지문과 함께 1회 기록하고 live.log 에 알림.
- 예약 해제는 하지 않는다: 기존 결제서를 무효화하는 공식 방법이 확인되지 않았기 때문(사용자 지시:
  주문 만료와 원장 미정산만으로 무효라고 판단하지 말 것). 해제 방식이 승인되면 그때 추가.
- 늦은 입금 감시: 기록된 예약 단위에 v20 payment/settle/conflict 기록이 생기거나 원장 정산이 나오면 알림.
- 손님 이름은 내부 기록에만 남긴다(포럼 등 공개 글에는 쓰지 않음).
읽기 전용(예약·카드·결제서 파일은 건드리지 않음).
"""
import json, time, datetime as dt, urllib.request, sys, subprocess
KEEP = {'u-1456b1c7bf3e', 'u-1a8af8d459c8'}   # 옛 주소 결제서(모경수·조민정): 사용자 결정으로 유지
PY = '/home/user/miniconda3/envs/AX/bin/python'
from pathlib import Path

OPS = Path('/home/user/student/AX/ai-agent-engineering-101-round4/submissions/25512082/round-4')
HERE = Path('/home/user/ax-round4-backup/claude-scripts')
LIVE = HERE / 'live.log'
OUT = Path('/home/user/ax-round4-backup/holds_30m.jsonl')
STATE = HERE / 'hold30_state.json'
BASE = 'https://market.ourolabs.ai'
LIMIT = 30 * 60
OPEN = ('sent', 'delivery_unknown', 'issuing', 'held')
DRY = '--dry' in sys.argv
END = dt.datetime(2026, 12, 16, 0, 30).timestamp()


def live(tag, msg):
    line = f"[{dt.datetime.now():%m/%d %H:%M:%S}] {tag} | {msg}"
    if DRY: print(line); return
    with LIVE.open('a') as f: f.write(line + '\n')


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=20) as r: return json.loads(r.read())


S = json.loads(STATE.read_text()) if STATE.exists() and not DRY else {'seq': None, 'flagged': {}, 'settled': [], 'late': []}
if S['seq'] is None: S['seq'] = 135000   # 12/11 00시 이전 원장 seq
shops = set()


def scan_ledger():
    while True:
        page = get(f"/api/ledger?after={S['seq']}")
        if not page: return
        for e in page:
            d = e['data']
            if e['kind'] == 'join' and d.get('name') == 'quick_shelf': shops.add(d.get('url'))
            if e['kind'] == 'settle' and d.get('unit'):
                S['settled'].append(d['unit'])   # 단위 id는 시장 전체에서 고유
            S['seq'] = e['seq']
        S['settled'] = S['settled'][-20000:]
        if len(page) < 100: return


def latest_issue():
    out = {}
    for l in (OPS / 'checkout-vault.jsonl').read_text().splitlines():
        try: v = json.loads(l)
        except Exception: continue
        if v.get('unit') and (v['unit'] not in out or v['issued_at'] > out[v['unit']]['issued_at']): out[v['unit']] = v
    return out


def names():
    try: return {p['unit']: p.get('name', '') for p in json.loads((OPS / 'card.json').read_text())['products']}
    except Exception: return {}


while time.time() < END:
    try:
        scan_ledger()
        st = json.loads((OPS / 'reservation-state.json').read_text())
        alerts = st.get('alerts', {}); iss = latest_issue(); nm = names(); now = time.time()
        for u, r in st['units'].items():
            if r.get('phase') not in OPEN or u in S['settled']: continue
            v = iss.get(u)
            if not v or now - v['issued_at'] < LIMIT: continue
            pay = [k for k in alerts if k.endswith(':' + u) and k.startswith(('payment:', 'settle:', 'conflict:'))]
            if S['flagged'].get(u) == v['issued_at']: continue
            if now < S.setdefault('retry', {}).get(u, 0): continue   # 열린 주문으로 보류된 건은 5분 뒤 재확인   # 같은 결제서만 1회 처리(재발급된 새 결제서는 다시 판단)
            rec = {'at': f'{dt.datetime.now():%m/%d %H:%M:%S}', 'unit': u, 'buyer': v.get('buyer') or r.get('buyer'),
                   'product': nm.get(u, ''), 'price': v.get('price'), 'issued': f"{dt.datetime.fromtimestamp(v['issued_at']):%m/%d %H:%M:%S}",
                   'minutes': round((now - v['issued_at']) / 60), 'digest': v.get('digest'), 'shop_url': None,
                   'phase': r.get('phase'), 'payment_record': pay, 'released': False,
                   'note': '30분 미입금 · 해제 보류(기존 결제서 무효화 공식 방법 미확인)'}
            S['flagged'][u] = v['issued_at']
            if u not in KEEP and not DRY and not pay:   # (user 12/11 07시) 30분 미입금 즉시 취소: 검증된 해제 절차(release_30m.py) 실행
                try:
                    o = subprocess.run([PY, str(HERE / 'release_30m.py'), '--apply', f"{u}={rec['buyer']}"], cwd=str(HERE), capture_output=True, text=True, timeout=240).stdout
                    j = json.loads(o[o.index('{'):]); x = j['results'][0]
                    rec['released'] = bool(x['release']); rec['note'] = '30분 미입금 → 해제·재판매' if x['release'] else f"해제 안 함: {x['reasons']}"
                    if not x['release'] and any('open order' in r for r in x['reasons']):
                        S['flagged'].pop(u, None); S['retry'][u] = now + 300; rec['note'] += ' · 5분 뒤 재확인'
                except Exception as e:
                    rec['note'] = f'해제 실패 {type(e).__name__}'
            if not DRY:
                with OUT.open('a') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
            live('30분 미입금', f"{rec['buyer']} · {rec['product'][:24]} {u} {rec['price']:,} · 발급 {rec['issued']} ({rec['minutes']}분 경과) · 원장 정산 없음"
                 + (f" · v20 결제 기록 {pay}" if pay else '') + f" · {rec['note']}")
        for u in list(S['flagged']):   # 늦은 입금·정산 감시
            if u in S['settled'] and u not in S['late'] and (iss.get(u) or {}).get('issued_at', 0) > S['flagged'][u]:
                S['late'].append(u); continue   # 새 결제서로 재판매·정산된 것(늦은 입금 아님)
            if u in S['settled'] and u not in S['late']:
                S['late'].append(u); live('늦은 정산', f'30분 미입금으로 기록했던 {u} 정산 확인 → 정상 판매로 처리')
            pay = [k for k in alerts if k.endswith(':' + u) and k.startswith(('payment:', 'conflict:'))]
            if pay and ('pay:' + u) not in S['late']:
                S['late'].append('pay:' + u); live('늦은 입금', f'30분 미입금으로 기록했던 {u} 결제 기록 {pay} → 즉시 확인 필요')
        if not DRY: STATE.write_text(json.dumps(S, ensure_ascii=False))
    except Exception as e:
        live('오류', f'hold30_watch: {type(e).__name__}: {str(e)[:120]}')
    if DRY: break
    time.sleep(60)
