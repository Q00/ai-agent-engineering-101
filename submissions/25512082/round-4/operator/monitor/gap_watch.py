#!/usr/bin/env python3
"""Claude 보조 감시 (읽기 전용 + 미니앱 알림). 기존 qs-* 감시가 다루지 않는 빈틈만 담당.
- checkout_offer commit 발급/오류, 도구 Traceback, 모델 호출 시간초과
- 매입(supply)·만료·정산 원장 이벤트 기록과 실현손익 누계
- 예약 해제 기록, 프로세스·터널·미니앱 중단
- 짝수시 +12분: 기본·보충 보고 전달 확인 + 운영 현황(순위·지갑·판매 가능 재고·예약·실현손익)
모든 이벤트는 live.log(터미널 tail -f 용)와 events.log에 남김. 거래·송금·파일 변경 없음.
"""
import datetime as dt, fcntl, json, os, subprocess, sys, time, urllib.request
from pathlib import Path

HOME = Path('/home/user')
OPS = HOME / 'student/AX/ai-agent-engineering-101-round4/submissions/25512082/round-4'
DIR = HOME / 'ax-round4-backup/claude-scripts'
STATE = DIR / 'gap_watch_state.json'
LIVE = DIR / 'live.log'
EVENTS = DIR / 'events.log'
APP = 'http://127.0.0.1:8801'
M = 'https://market.ourolabs.ai'
RPC = 'https://rpc-testnet.maroo.io'
WALLET = '0xc7c70f89236c7ef4affe6cf3cf9aaa60ddff2d76'
SUBJECT = '운영 감시(Claude)'
PROCS = {
    'Seller 키트': 'agent_kit.py run',
    '터널': 'cloudflared tunnel',
    '예약 안전 감시': 'reservation_safety/logic.py watch',
    '포럼 홍보': 'qs-forum-promo-with-urgent.py',
    '판매 정산 알림': 'qs-all-sale-notices.py',
    '예약 답변 감시 관리': 'qs-reservation-reply-supervisor.py',
    '예약 답변 감시': 'qs-reservation-reply-watch.py',
    '원장 보충보고': 'qs-report-continuous-ledger.py',
    '거래 단계 감시': 'qs-dec5-transaction-stage-watch.py',
    '만료 예외 알림': 'qs-dec6-exception-notice.py',
    '보고 완료 알림': 'qs-report-completion-notice.py',
}
KST = dt.timezone(dt.timedelta(hours=9))

lock = (DIR / 'gap_watch.lock').open('a')
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


def now_s():
    return dt.datetime.now(KST).strftime('%m/%d %H:%M:%S')


def http(url, payload=None, timeout=15):
    req = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None,
                                 headers={'Content-Type': 'application/json', 'User-Agent': 'curl/8'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def rpc(method, params):
    out = subprocess.run(['curl', '-s', '-m', '15', RPC, '-H', 'Content-Type: application/json', '-d',
                          json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params})],
                         capture_output=True, text=True).stdout
    return json.loads(out)['result']


def log(kind, text, notify=False):
    line = f'[{now_s()}] {kind} | {text}'
    for p in (LIVE, EVENTS):
        with p.open('a') as f:
            f.write(line + '\n')
    print(line, flush=True)
    if False:  # 12/07 사용자 지시: 미니앱은 손님 응대 우선, 알림은 터미널(live.log)만
        try:
            http(APP + '/api/chat', {'user': SUBJECT, 'text': f'{kind}: {text}'[:1900]}, timeout=30)
        except Exception as e:
            with LIVE.open('a') as f:
                f.write(f'[{now_s()}] 미니앱 알림 실패 | {type(e).__name__}\n')


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {'cursor': int(sys.argv[1]), 'realized': float(sys.argv[2]), 'react_off': os.path.getsize(OPS / 'logs/react.jsonl'),
            'kit_off': os.path.getsize(OPS / 'logs/agent-kit.log'), 'released': [], 'down': [], 'net_fail': 0,
            'report_slot': None, 'costs': {}}


def save(st):
    tmp = STATE.with_suffix('.tmp')
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1))
    tmp.replace(STATE)


def inventory():
    sys.path.insert(0, str(OPS / 'runtime/v5.2'))
    import market_kit as mk
    m = mk.Market(M, (HOME / '.ax-round4-owner').read_text().strip())
    key = mk.load_key(OPS / 'shop_wallet.key')
    shop = next(x for x in m.c.get(M + '/api/shops').json()['shops'] if x['name'] == 'quick_shelf')
    m.join('shop', 'quick_shelf', key, shop['url'], tries=1)
    inv = m.call('GET', '/api/inventory', 'shop').json()
    return inv['units'] if isinstance(inv, dict) else inv


def check_procs(st):
    ps = subprocess.run(['ps', '-eww', '-o', 'args='], capture_output=True, text=True).stdout
    ps = '\n'.join(l for l in ps.splitlines() if not any(x in l for x in ('grep', ' -c ', 'bash -', 'sh -c', 'gap_watch')))
    down = [n for n, pat in PROCS.items() if pat not in ps]
    for n in down:
        if n not in st['down']:
            log('프로세스 중단', f'{n} 프로세스가 보이지 않습니다. Claude가 원인을 확인합니다. 판매·고객 응대는 기존 정책대로 계속하세요.', True)
    for n in st['down']:
        if n not in down:
            log('프로세스 복구', f'{n} 프로세스가 다시 확인됩니다.', True)
    st['down'] = down
    dup = [n for n, pat in PROCS.items() if ps.count(pat) > 1 and n != '터널']
    if dup and st.get('dup') != dup:
        log('중복 실행', ', '.join(dup), True)
    st['dup'] = dup


def check_net(st):
    ok = True
    try:
        shop = next(x for x in http(M + '/api/board?round=4')['shops'] if x['name'] == 'quick_shelf')
        url = shop['card']['url']
        out = subprocess.run(['curl', '-s', '-o', '/dev/null', '-w', '%{http_code}', '-m', '15', url + '/.well-known/agent-card.json'],
                             capture_output=True, text=True).stdout
        ok = out == '200' and shop.get('alive', True)
        http(APP + '/api/state', timeout=10)
    except Exception:
        ok = False
    st['net_fail'] = 0 if ok else st['net_fail'] + 1
    if st['net_fail'] == 2:
        log('터널·미니앱 응답 실패', '연속 2회 공개 카드 또는 미니앱 응답 실패', True)


def check_react(st):
    p = OPS / 'logs/react.jsonl'
    with p.open('rb') as f:
        f.seek(st['react_off'])
        while line := f.readline():
            if not line.endswith(b'\n'):
                break
            st['react_off'] = f.tell()
            try:
                e = json.loads(line)
            except ValueError:
                continue
            a, args, obs = e.get('action'), e.get('args') or {}, str(e.get('observation') or '')
            if a == 'checkout_offer' and args.get('mode') == 'commit':
                desc = f"{args.get('buyer')} · {args.get('unit')} · {args.get('grade')} · {args.get('price')}크레딧"
                if '"checkout_jwt"' in obs:
                    log('구매 확정·결제서 발급(commit)', desc + ' · 서명 원본 반환, 송신·입금 확인 전', True)
                else:
                    log('결제서 발급 실패(commit)', desc + ' · ' + obs[:200], True)
            elif a in ('market_expansion', 'seq_rebuy', 'shop_ops') and args.get('op') not in ('prices',):
                log('매입 도구 실행', f'{a} {json.dumps(args, ensure_ascii=False)[:150]} → {obs[:200]}', True)
            if 'Traceback' in obs or '"ok": false' in obs[:40]:
                log('도구 오류', f'{a} · {obs[:240]}', True)
            if a == 'customer_catalog' or a == 'reply':
                st['last_customer'] = e.get('ts')


def check_kitlog(st):
    p = OPS / 'logs/agent-kit.log'
    with p.open('rb') as f:
        f.seek(st['kit_off'])
        data = f.read()
        st['kit_off'] = f.tell()
    for line in data.decode(errors='ignore').splitlines():
        low = line.lower()
        if ('timed out' in low or 'timeout' in low or 'error' in low or '시간초과' in line) and '[mind]' not in line:
            log('Seller 오류·시간초과', line[:300], True)


def check_ledger(st):
    while True:
        page = http(f"{M}/api/ledger?after={st['cursor']}", timeout=30)
        if not page:
            return
        for e in page:
            d = e['data']
            if 'quick_shelf' not in json.dumps(d) and 'foot-coast-meter-sodium' not in json.dumps(d):
                continue
            k = e['kind']
            if k == 'supply':
                for u in d.get('units', []):
                    st['costs'][u] = d['total'] / max(1, len(d['units']))
                log('매입 원장', f"#{e['seq']} {d.get('sku')} {d.get('qty')}개 {d.get('total')}크레딧 · 보관비 {d.get('storage')} · 수수료 {d.get('fees')}", True)
            elif k == 'expire':
                st['realized'] -= d.get('cost', 0)
                log('만료 원장', f"#{e['seq']} {d.get('units')} 원가 {d.get('cost')} 손실 → 실현손익 {st['realized']:,.3f}", False)
            elif k == 'settle':
                cost = st['costs'].get(d.get('unit'))
                net = d.get('amount', 0) - d.get('shop_fee', 0)
                if cost is None:
                    log('정산 원장', f"#{e['seq']} {d.get('name')} {d.get('grade')} {d.get('amount')} · 순수취 {net} · 원가 미확인(실현손익 미반영)", False)
                else:
                    st['realized'] += net - cost
                    log('정산 원장', f"#{e['seq']} {d.get('name')} {d.get('grade')} {d.get('amount')} · 순수취 {net} · 원가 {cost:.0f} · 상품 실현 {net - cost:+,.0f} → 누계 {st['realized']:,.3f}", False)
            else:
                log('원장 기타', f"#{e['seq']} {k} {json.dumps(d, ensure_ascii=False)[:200]}", False)
        st['cursor'] = page[-1]['seq']
        if len(page) < 500:
            return


def check_release(st):
    rs = json.loads((OPS / 'reservation-state.json').read_text())
    for u, v in rs.get('released', {}).items():
        key = f"{u}:{v.get('at', v.get('released_at'))}"
        if key not in st['released']:
            st['released'].append(key)
            if st.get('released_init'):
                log('예약 해제', f'{u} · {json.dumps(v, ensure_ascii=False)[:200]}', True)
    st['released_init'] = True


def periodic(st):
    t = dt.datetime.now(KST)
    if t.hour % 2 or t.minute < 12:
        return
    slot = t.strftime('%Y-%m-%dT%H')
    if st['report_slot'] == slot:
        return
    st['report_slot'] = slot
    hh = f'{t.hour:02d}'
    chat = http(APP + '/api/state')['chat']
    since = t.replace(minute=0, second=0).timestamp() - 60
    base = any(c.get('who') == '정기보고' and c.get('ts', 0) >= since for c in chat) or \
        any('정기보고' in str(c.get('who')) and c.get('ts', 0) >= since for c in chat)
    supp = any('보충보고' in str(c.get('who')) and c.get('ts', 0) >= since for c in chat)
    rank = next((x.get('rank') for x in http(M + '/api/board?round=4')['shops'] if x['name'] == 'quick_shelf'), '미확인')
    bal = int(rpc('eth_getBalance', [WALLET, 'latest']), 16) / 1e15
    card = {p['unit']: p for p in json.loads((OPS / 'card.json').read_text())['products']}
    rs = json.loads((OPS / 'reservation-state.json').read_text())
    active = [u for u, e in rs['units'].items() if e.get('phase') in {'held', 'issuing', 'sent', 'delivery_unknown', 'legacy'}]
    try:
        inv = inventory()
        for u in inv:
            st['costs'][u['unit']] = u['cost']
        sell, mism = [], []
        for u in inv:
            c = card.get(u['unit'])
            if c and c.get('quantity') == 1 and u['unit'] not in active:
                (sell if c.get('grade') == u['grade'] else mism).append(
                    f"{c['name'][:14]} {u['grade']} {c['price']:,}" if c.get('grade') == u['grade'] else f"{c['name'][:14]} 카드 {c.get('grade')}≠인증 {u['grade']}")
        stock = ' / '.join(sell) or '없음'
        mismatch = (' · 카드 등급 불일치: ' + ' / '.join(mism)) if mism else ''
    except Exception as e:
        stock, mismatch = f'조회 실패({type(e).__name__})', ''
    text = (f"{hh}시 운영 현황 · 순위 {rank}위 · 판매 지갑 {bal:,.3f} · 판매 가능 {stock}{mismatch} · 미결제 예약 {len(active)}건 · "
            f"원장 #{st['cursor']} · 누적 실현손익 {st['realized']:,.3f}(만료 원가·정산 순수취 기준, 보관비·가스 별도) · "
            f"기본보고 {'전달 확인' if base else '미확인'} · 보충보고 {'전달 확인' if supp else '미확인'}")
    log('정기 운영 현황', text, True)
    if not (base and supp):
        log('정기보고 누락', f"{hh}시 기본보고 {'O' if base else 'X'} · 보충보고 {'O' if supp else 'X'}", True)


st = load_state()
log('보조 감시 시작', f"원장 #{st['cursor']} · 실현손익 기준 {st['realized']:,.3f}")
last_net = 0
while True:
    for fn in (check_procs, check_react, check_kitlog, check_ledger, check_release, periodic):
        try:
            fn(st)
        except Exception as e:
            st.setdefault('errs', {})
            n = st['errs'].get(fn.__name__, 0) + 1
            st['errs'][fn.__name__] = n
            if n == 3:
                log('보조 감시 오류', f'{fn.__name__} {type(e).__name__}: {str(e)[:150]}', False)
        else:
            st.get('errs', {}).pop(fn.__name__, None)
    if time.time() - last_net > 300:
        check_net(st)
        last_net = time.time()
    save(st)
    time.sleep(30)
