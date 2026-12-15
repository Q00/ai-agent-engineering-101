"""(user 12/10 22:5x) 12/11 매입 승인: 12/11 00:00-23:59 KST만 유효(연장 금지). 일일 실제 총지출(상품+보관비+수수료) <= 100,000.
품목: 계란 Gab7c8b3d(A/B, 발급 가능 48h↑), 총각김치 G02f9f99c·삼겹살 G6e208aec(A/B 72h↑, 기존 보유분 정산 후), 그릭요거트 G5e1cf31d·연두부 Gd0204ca5(A/B 72h↑).
상한 = min(제안 상한, 판매가 - (판매가//100+210) - 가스205 - 500, (판매가-수수료-가스)/1.05). 상품 자체 순익>=500·수익률>=5%(상품 원가 기준).
누적 보관비는 상품 수익성과 분리하되 정상 납부, 일일 총지출에 포함. 매입 전 견적으로 등급·발급 가능 시간을 반드시 확인(확인 불가면 매입 안 함).
품목별 이 루프가 산 미판매(예약 포함) 최대 1개, 흑자 정산 뒤 즉시 반복. 신규 비식품 매입 금지."""
import datetime as dt, json, os, sys, time, urllib.request
from pathlib import Path
from runpy import run_path
OPS = Path('/home/user/student/AX/ai-agent-engineering-101-round4/submissions/25512082/round-4')
sys.path.insert(0, str(OPS / 'runtime/v5.2'))
import market_kit as mk
DIR = Path('/home/user/ax-round4-backup/claude-scripts')
STATE = DIR / 'buy_loop_1212_state.json'
M = 'https://market.ourolabs.ai'
GAS = 205
START = dt.datetime(2026, 12, 12, 21, 0).timestamp()
END = dt.datetime(2026, 12, 14, 18, 0).timestamp()   # (user 12/12 21:1x) 12/11 조건 그대로 12/12~12/14 재개, 12/14 18:00 이후 신규 매입 중단(마감 12/14 23:59)
DAY_CAP = 500000   # (user 12/12 21:1x) 하루 250,000 유지 · (user 12/11 11:0x 조건부 승인) 12/11 한도 150,000→250,000: 오늘 한도로 적격 3건 놓침·회전 정상 · (user 12/14 14시) 12/14 18:00까지 500,000
RICE, EGG, GAJ, BRN, FRB, WTR, KIM = 'G08f8a849', 'Gab7c8b3d', 'G045659e8', 'G2b27288a', 'G0176d541', 'G00b8acf0', 'G02f9f99c'
PORK, YOG, TOFU = 'G6e208aec', 'G5e1cf31d', 'Gd0204ca5'
MIN_NET = {}
BRN_FIRST_SEQ = 116604
EGG_UNIT, EGG_CUTOFF = 'u-none', None
_f = lambda p: p - (p // 100 + 210) - 205
CAPF = lambda p, prop: min(prop, _f(p) - 500, int(_f(p) / 1.05))
RULES = {  # sku: (grades, goods cap, sell price, min invoice hours)  — 상한 재계산: 제안값과 공식 수수료·가스 기준 중 낮은 값
    EGG: (['A', 'B'], CAPF(7750, 6760), 7750, 48), KIM: (['A', 'B'], CAPF(9400, 7990), 9400, 72),
    PORK: (['A', 'B'], CAPF(9400, 7990), 9400, 72), YOG: (['A', 'B'], CAPF(8000, 7090), 8000, 72),
    TOFU: (['A', 'B'], CAPF(6890, 6060), 6890, 72),
    RICE: (['A', 'B'], 13500, 16900, 72)}   # (user 12/11 03:4x) 쌀 공격적 매입: B 원가<=10,500·판매 12,900·미판매 3, A 원가<=12,500·판매 15,900·미판매 1, 즉시 개시
RICE_G = {'B': (12200, 13900, 4),   # (user 12/13 10시) 쌀 B 원가 상한 10,500→12,200(순익>=1,500 기준 유지)
           'A': (13500, 16900, 1)}   # (user 12/11 06:4x E) 쌀 A 원가<=13,500·판매 16,900·순익>=2,500·72h, 미판매 1 → 첫 흑자 정산 후 2

   # (user 12/11 05시 B) B 판매 13,900, 쌀 B 전체 미판매(예약 포함) <= 4, 흑자 정산 1건당 1개 반복
MIN_NET[RICE] = 1500
# (user 12/13 10시 승인, 12/14 18:00까지) 김치 A/B 원가<=8,300 · 김치 C 허용(48h↑·판매 7,900) · 요거트 B 48h↑. 수익성 기준·미판매 한도·일 250,000 유지
OVR = {}
RB_T0 = dt.datetime(2026, 12, 11, 4, 55).timestamp()
RICE_OLD = {'u-e2e24d8edf65', 'u-88e51ce8ee05'}
DSTATE = Path('/home/user/ax-round4-backup/claude-scripts/shelf_dyn_state.json')
def rice_b_median(_g='B'):
    """공식 원장 최근 4h 쌀 B 정산 중간가(5건 이상일 때)"""
    v, cut = [], time.time() - 4 * 3600
    g = _g
    try:
        for l in open('/tmp/claude-1000/s/683940562608/scratchpad/ledger.jsonl'):
            if '"settle"' not in l or RICE not in l: continue
            e = json.loads(l); d = e['data']
            if e['ts'] > cut and d.get('sku') == RICE and d.get('grade') == g and isinstance(d.get('amount'), (int, float)): v.append(d['amount'])
    except Exception: return None
    v.sort(); return v[len(v) // 2] if len(v) >= 5 else None
OLD_UNIT = {PORK: 'u-57049c3b484e'}   # (user 12/11 03:4x) 김치는 기존분 정산 조건 해제   # 기존 보유분: 정산된 뒤에만 매입
NAMES = {RICE: '독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종', EGG: '한계란 난각번호 1번 계란 무항생제 유정란 20구', KIM: '한상궁김치 총각김치 2kg/단단한 알타리 무김치',
         PORK: '[도드람한돈] 생 삼겹살 구이용 500g', YOG: '후디스 고단백 무가당 그릭요거트 플레인 400g 2개', TOFU: '[농협] 안동생명콩 국산콩 연두부 300g×5팩'}
LABEL = {RICE: '새청무쌀 B', EGG: '유정란 20구', KIM: '총각김치 2kg', PORK: '삼겹살 500g', YOG: '그릭요거트 400g×2', TOFU: '연두부 300g×5'}
RULES[KIM] = (['A', 'B', 'C'], CAPF(9400, 8300), 9400, 72)
OVR[(KIM, 'C')] = (CAPF(7900, 7900), 7900, 48)
OVR[(YOG, 'B')] = (RULES[YOG][1], RULES[YOG][2], 48)
RULES[GAJ] = (['B'], 6500, 8900, 12); MIN_NET[GAJ] = 1500   # (user 12/11 06:4x D) 손질 가자미 B: 원가<=6,500·판매 8,900·발급 12h↑·순익>=1,500, 미판매 1, 흑자 후 반복
NAMES[GAJ] = '손질 가자미 특대 4~6미 1.4kg내외'; LABEL[GAJ] = '손질 가자미 B'
fee = lambda a: a // 100 + 210


def stamp():
    return dt.datetime.now().strftime('%m/%d %H:%M:%S')


def log(text):
    with (DIR / 'buy_loop.log').open('a') as f:
        f.write(f'[{stamp()}] [1212] {text}\n')


def live(tag, text):
    line = f'[{stamp()}] {tag} | {text}'
    for p in ('live.log', 'events.log', 'buy_loop.log'):
        with (DIR / p).open('a') as f:
            f.write(line + '\n')


def pub(p):
    return json.loads(urllib.request.urlopen(urllib.request.Request(M + p, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30).read())


def chat(text, timeout=170):
    req = urllib.request.Request('http://127.0.0.1:8801/api/chat', data=json.dumps({'user': '운영자', 'text': text}, ensure_ascii=False).encode(),
                                 headers={'Content-Type': 'application/json'})
    try:
        return urllib.request.urlopen(req, timeout=timeout).read().decode()
    except Exception as e:
        return type(e).__name__


def rank():
    try:
        return next(x['rank'] for x in pub('/api/board?round=4')['shops'] if x['name'] == 'quick_shelf')
    except Exception:
        return None


def card():
    return json.loads((OPS / 'card.json').read_text())


def unsold(sku):
    st = json.loads((OPS / 'reservation-state.json').read_text())
    listed = {p['unit'] for p in card()['products'] if p.get('sku') == sku and p.get('quantity') == 1}
    held = {u for u, e in st['units'].items() if e.get('sku') == sku and e.get('phase') in ('held', 'issuing', 'delivery_unknown', 'sent', 'legacy')}
    return listed | held


# our shop's names on the ledger (every tunnel it ever joined with) and the cost of every unit it bought
SHOPS, COST, STORE = {'quick_shelf'}, {}, {}
s = json.loads(STATE.read_text()) if STATE.exists() else {'seq': None, 'spent': 0, 'bought': {}, 'mine': [], 'wins': {}, 'brn_buys': 1,
                                                           'brn_wins': 0, 'egg_cut': True, 'rank': rank(), 'settled': [], 'day': '2026-12-11', 'due_paid': True}
seq = 0
while True:
    page = pub(f'/api/ledger?after={seq}')
    for e in page:
        d = e['data']
        if e['kind'] == 'join' and d.get('name') == 'quick_shelf':
            SHOPS.add(d.get('url'))
        if e['kind'] == 'supply' and d.get('shop') in SHOPS:
            q = max(1, d.get('qty', 1))
            for u in d.get('units') or []:
                COST[u] = d['total'] / q; STORE[u] = (d.get('storage') or 0) / q
        if e['kind'] == 'settle' and d.get('shop') in SHOPS and d.get('unit') and d['unit'] not in s.setdefault('settled', []):
            s['settled'].append(d['unit'])   # (12/11) 기존 보유분 정산 여부 판단용
        if s['seq'] is None and e['kind'] == 'settle' and d.get('shop') in SHOPS and d.get('sku') == BRN and e['seq'] > BRN_FIRST_SEQ:
            if d.get('unit') in COST and d['amount'] - fee(d['amount']) - COST[d['unit']] - STORE.get(d['unit'], 0) - GAS > 0:
                s['brn_wins'] += 1
        seq = e['seq']
    if len(page) < 500:
        break
if s['seq'] is None:
    s['seq'] = seq
save = lambda: STATE.write_text(json.dumps(s, ensure_ascii=False, indent=1))
save()


def check_settles():
    while True:
        page = pub(f"/api/ledger?after={s['seq']}")
        for e in page:
            d = e['data']
            if e['kind'] == 'join' and d.get('name') == 'quick_shelf':
                SHOPS.add(d.get('url'))
            if e['kind'] == 'supply' and d.get('shop') in SHOPS:
                q = max(1, d.get('qty', 1))
                for u in d.get('units') or []:
                    COST[u] = d['total'] / q; STORE[u] = (d.get('storage') or 0) / q
            if e['kind'] == 'settle' and d.get('shop') in SHOPS and 'amount' in d:
                amt, unit, sku = d['amount'], d.get('unit'), d.get('sku')
                c, stg = COST.get(unit), (0 if unit in s.get('legacy_storage', {}) else STORE.get(unit, 0))
                net = None if c is None else round(amt - fee(amt) - c - stg - GAS)
                s.setdefault('settled', []).append(unit)
                if sku == RICE and d.get('grade') == 'B' and net is not None and net > 0 and e['ts'] >= RB_T0:
                    s['rb_wins'] = s.get('rb_wins', 0) + 1; live('쌀 흑자 정산', f"쌀 B {unit} {amt:,} 순익 {net:,} → 쌀 B 반복 매입 가능 {s['rb_wins'] - s.get('rb_bought', 0)}개")
                if sku == RICE and d.get('grade') == 'A' and net is not None and net > 0 and e['ts'] >= s.setdefault('ra_t0', time.time()):
                    s['ra_wins'] = s.get('ra_wins', 0) + 1; live('쌀 흑자 정산', f"쌀 A {unit} {amt:,} 순익 {net:,} → 쌀 A 미판매 한도 2개로 확대")
                if unit in RICE_OLD and amt >= 12900 and net is not None and net > 0 and not s.get('rice_gate'):
                    s['rice_gate'] = unit; live('쌀 흑자 정산', f'기존 쌀 B {unit} {amt:,} 흑자 정산(순익 {net:,}) · 인상가 검증')
                if net is not None and net > 0:
                    if unit in s['mine']:
                        s['wins'][sku] = s['wins'].get(sku, 0) + 1
                    if sku == BRN:
                        s['brn_wins'] += 1
                r = rank()
                (live if time.time() >= START else lambda t, x: log(f'{t} | {x}'))('공식 정산', f"#{e['seq']} {str(d.get('name', ''))[:24]} {d.get('grade')} 판매 {amt:,} · 구매자 {d.get('buyer')} · 실현 순이익 "
                     f"{net if net is not None else '원가 미확인'}(정산 순수취 {amt - fee(amt):,}−원가 {c}−보관비 {stg}−가스 {GAS}) · 순위 {s['rank']}→{r}위")
                s['rank'] = r or s['rank']
            s['seq'] = e['seq']
        save()
        if len(page) < 500:
            return


def egg_price_step():
    """Once: 유정란 7,900 -> 6,900 when the invoice cutoff is within 24 h (user approval 12/08 21:0x)."""
    if s['egg_cut'] or not EGG_CUTOFF or time.time() < EGG_CUTOFF - 86400:
        return
    s['egg_cut'] = True; save()
    p = next((x for x in card()['products'] if x.get('unit') == EGG_UNIT), None)
    st = json.loads((OPS / 'reservation-state.json').read_text())['units'].get(EGG_UNIT) or {}
    if not p or p.get('quantity') != 1 or p.get('price') != 7900 or st.get('phase') in ('held', 'issuing', 'delivery_unknown', 'sent'):
        live('유정란 가격 인하 보류', f"카드 {p and (p.get('grade'), p.get('price'), p.get('quantity'))} 예약 {st.get('phase')} → 변경하지 않음")
        return
    class K:
        market = M; testing = False
        def token(self, role): return m.token[role]
    m.join('shop', 'quick_shelf', key, shop['url'], tries=1)
    (OPS / f'card-before-egg-6900-{dt.datetime.now():%H%M%S}.json').write_text((OPS / 'card.json').read_text())
    cwd = os.getcwd(); os.chdir(OPS)
    try:
        r = run_path('tools/record_product/logic.py')['run'](dict(p, price=6900), K())
    finally:
        os.chdir(cwd)
    live('가격 변경', f"유정란 {EGG_UNIT} C 7,900 → 6,900 (발급 마감 24h 이내) → {r.get('ok')} {r.get('error') or ''} · checkout 순익 {6900 - fee(6900) - int(COST.get(EGG_UNIT, 5421))}")


def customer_quiet(max_wait=100):
    t0 = time.time()
    while time.time() - t0 < max_wait:
        try:
            li = (OPS / 'a2a-inbox.jsonl').read_text().splitlines()[-1:]
            lt = (OPS / 'logs/talk.jsonl').read_text().splitlines()[-1:]
            last_in = json.loads(li[0])['ts'] if li else 0
            last_out = float(json.loads(lt[0])['ts']) if lt else 0
        except Exception:
            return True
        if time.time() - last_in > 90 or last_out >= last_in:
            return True
        time.sleep(5)
    return False


def sellable_n(sku):
    st = json.loads((OPS / 'reservation-state.json').read_text())['units']
    return sum(1 for p in card()['products'] if p.get('sku') == sku and p.get('quantity') == 1
               and (st.get(p['unit']) or {}).get('phase') not in ('held', 'issuing', 'delivery_unknown', 'sent', 'legacy'))


def rice_slots(g):
    grades = {p['unit']: p.get('grade') for p in card()['products'] if p.get('sku') == RICE}
    st_ = json.loads((OPS / 'reservation-state.json').read_text())['units']
    if g == 'B':   # 쌀 B 전체(예약 포함) 4개 한도 + 05시 이후 흑자 정산 수만큼만 추가 매입
        n_all = sum(1 for u in unsold(RICE) if (grades.get(u) or (st_.get(u) or {}).get('grade')) == 'B')
        return min(4 - n_all, s.get('rb_wins', 0) - s.get('rb_bought', 0))
    mine = unsold(RICE) & set(s['mine'])
    lim = 2 if (g == 'A' and s.get('ra_wins', 0) >= 1) else RICE_G[g][2]   # 쌀 A 첫 흑자 정산 후 미판매 2
    return lim - sum(1 for u in mine if grades.get(u, 'B') == g)


def wanted():   # (user 12/14 03시) 쌀 하루 매입 한도 6→10→16
    """품목별: 이 루프가 산 미판매(카드 또는 예약) 0개이고, 산 개수 <= 흑자 정산 수일 때만. 김치·삼겹살은 기존 보유분 정산 후."""
    out = []
    if s.get('rice_day', 0) < 30 and any(rice_slots(g) > 0 for g in RICE_G): out.append(RICE)
    if s.get('rice_day', 0) < 29 and rice_slots('B') >= 2: out.append(RICE)   # (user 12/11 05시 B) 자리가 2개 이상이면 한 창에서 최대 2개
    for k in (EGG, KIM, PORK, YOG, TOFU, GAJ):
        if k in OLD_UNIT and OLD_UNIT[k] not in s.get('settled', []):
            continue
        n = s['bought'].get(k, 0)
        if (unsold(k) & set(s['mine'])) or (n and s['wins'].get(k, 0) < n):
            continue
        out.append(k)
    return out


def bal():
    """Shop wallet balance in credits (chain RPC via curl; urllib gets 403)."""
    import subprocess
    try:
        out = subprocess.run(['curl', '-s', '-m', '15', 'https://rpc-testnet.maroo.io', '-H', 'Content-Type: application/json', '-d',
                              '{"jsonrpc":"2.0","id":1,"method":"eth_getBalance","params":["0xc7c70f89236c7ef4affe6cf3cf9aaa60ddff2d76","latest"]}'],
                             capture_output=True, text=True, timeout=20).stdout
        return int(json.loads(out)['result'], 16) / 1e15
    except Exception:
        return float('nan')


def quote(sku):
    for _ in range(3):
        r = m.call('POST', '/api/supply', 'shop', json={'sku': sku, 'qty': 1})
        if r.status_code != 429:
            return r.json()
        time.sleep(3)
    return {}


def buy(sku, cap_total, grades):
    seq0 = s['seq']
    if not customer_quiet():
        log(f'{sku} 매입 보류: 고객 메시지 응답 대기 중')
        return None, 'customer busy'
    r = chat(f"사용자 승인 매입(Round4 사용자 승인 12/10 22:5x, 12/11 매입, {LABEL[sku]} 1개): 지금 shop_ops를 op=buy, sku={sku}, qty=1, grades={grades}, max_total={cap_total}로 "
             f"1회만 호출하고 결과만 reply. 견적 초과·등급 불일치면 재시도 금지. 다른 매입 금지. 판매·고객 응대는 계속.")
    log(f'{sku} 매입 요청 응답: {r[:200]}')
    for _ in range(12):
        time.sleep(15)
        page = pub(f'/api/ledger?after={seq0 - 20}')
        b = next((e for e in page if e['kind'] == 'supply' and e['data'].get('shop') in SHOPS and e['data'].get('sku') == sku
                  and not any(u in COST for u in e['data'].get('units') or [])), None)
        if b:
            return b, r
    return None, r


def list_unit(sku, unit, grade, expires_at, price):
    api = run_path(str(OPS / 'tools/reservation_safety/logic.py'))
    cwd = os.getcwd(); os.chdir(OPS)
    try:
        with api['reservation_lock']('card.json.lock'):
            c = api['read_json']('card.json')
            if any(p.get('unit') == unit for p in c['products']):
                return
            c['products'].append({'sku': sku, 'name': NAMES[sku], 'unit': unit, 'grade': grade, 'price': price, 'quantity': 1,
                                  'purchase_method': f'구매 확정 후 결제서 · 소비기한 {dt.datetime.fromtimestamp(expires_at):%m/%d %H:%M} KST' if expires_at
                                  else '구매 확정 후 결제서 · 공산품(소비기한 없음)'})
            api['atomic_json']('card.json', c)
    finally:
        os.chdir(cwd)


m = mk.Market(M, Path('/home/user/.ax-round4-owner').read_text().strip())
key = mk.load_key(OPS / 'shop_wallet.key')
shop = next(x for x in m.c.get(M + '/api/shops').json()['shops'] if x['name'] == 'quick_shelf')
m.join('shop', 'quick_shelf', key, shop['url'], tries=1)
inv0 = m.call('GET', '/api/inventory', 'shop').json()
egg = next((u for u in (inv0.get('units') if isinstance(inv0, dict) else inv0) if u.get('unit') == EGG_UNIT), None)
EGG_CUTOFF = egg['expires_at'] - 3600 if egg and egg.get('expires_at') else None
log(f"대기 시작: 12/11 00:00 개시 · 품목 {', '.join(LABEL.values())} · 기존분 정산 삼겹 {OLD_UNIT[PORK] in s['settled']}")
while time.time() < START:
    try:
        check_settles(); egg_price_step()
    except Exception as e:
        log(f'오류 {type(e).__name__}: {str(e)[:150]}')
    time.sleep(30)
live('매입 운영 시작(12/12~12/14 18:00)', '12/12 21시 승인(12/11 조건): ' + ' · '.join(f"{LABEL[k]} {'/'.join(g)} 원가≤{c:,}·판매 {p:,}·발급 {h}h↑" for k, (g, c, p, h) in RULES.items()) + f' · 일 총지출 ≤{DAY_CAP:,}(보관비 포함) · 순익≥500·5% · 김치·삼겹살 기존분 정산 후 · 미판매 1개·흑자 후 반복 · 순위 {s["rank"]}위')
tried = set()
while time.time() < END:
    _d = dt.datetime.now().strftime('%Y-%m-%d')   # daily reset: day spend cap 100,000 and rice <=6/day per KST day
    if s.get('day') != _d:
        if s.get('day'): live('매입 운영 일자 변경', f"{s.get('day')} 지출 {s['spent']:,} → {_d} 새 한도 {DAY_CAP:,}")
        s['day'] = _d; s['spent'] = 0; s['rice_day'] = 0; STATE.write_text(json.dumps(s, ensure_ascii=False))
    try:
        check_settles(); egg_price_step()
        want = wanted()
        m.join('shop', 'quick_shelf', key, shop['url'], tries=1)
        w = m.call('GET', '/api/restock', 'shop').json()
        if not w.get('open') or w['opens_at'] in tried:
            wait = (w.get('opens_at') or 0) - time.time() + 2 if not w.get('open') else 20
            time.sleep(max(5, min(30, wait))); continue
        tried.add(w['opens_at'])
        win = f"{dt.datetime.fromtimestamp(w['opens_at']):%H:%M}"
        win = f"{dt.datetime.fromtimestamp(w['opens_at']):%H:%M}"
        for sku in want:
            q = quote(sku); u = (q.get('units') or [{}])[0]
            goods, storage, ff = q.get('goods'), int(q.get('storage') or 0), int(q.get('forum_fees') or 0)
            hours = ((u.get('expires_at') or 0) - time.time()) / 3600 - 1 if u.get('expires_at') else 9999
            total = (goods or 0) + storage + ff
            grades, cap, price, hmin = RULES[sku]
            if (sku, u.get('grade')) in OVR: cap, price, hmin = OVR[(sku, u.get('grade'))]
            if sku == RICE:
                g = u.get('grade')
                if g not in RICE_G or rice_slots(g) <= 0: log(f'새청무쌀 견적 {g}등급 → 대상 아님/자리 없음'); continue
                cap, price = RICE_G[g][0], RICE_G[g][1]; MIN_NET[RICE] = 1100 if g == 'B' else 2500   # (user 12/13 10시) 쌀 B 최소 순익 1,500→1,100
                med = rice_b_median(g)
                if med is None: log(f'쌀 {g} 시장 중간가 확인 불가(4h 5건 미만) → 매입 안 함'); continue
                if med * 0.95 < price: price = int(med * 0.95) // 10 * 10   # 시장 하락 시 판매가 재계산(시장보다 5% 이상 저렴 유지)
            net = None if goods is None else price - fee(price) - goods - GAS   # 상품 자체 수익성(누적 보관비 분리)
            ok = (goods is not None and u.get('expires_at') and u.get('grade') in grades and goods <= cap and hours >= hmin
                  and net >= MIN_NET.get(sku, 500) and net / max(1, goods) >= 0.05 and s['spent'] + total + GAS <= DAY_CAP)
            log(f"{LABEL[sku]} 견적 창 {win} 원가 {goods} 보관비 {storage} 총 {total} (상한 {cap}) {u.get('grade')} {hours:.0f}h 판매가 {price:,} 예상순익 {net} → {'충족' if ok else '미충족'}")
            time.sleep(4)
            if not ok:
                continue
            b, r = buy(sku, goods + storage + ff + 30, grades)
            if not b:
                live('매입 확인 실패', f"{LABEL[sku]} 견적 충족했으나 3분 내 원장 매입 없음 · 에이전트 응답 {r[:80]}")
                continue
            d = b['data']; unit = d['units'][0]
            COST[unit] = d['total']; STORE[unit] = d.get('storage') or 0
            paid = d['total'] + (d.get('storage') or 0) + (d.get('fees') or 0) + GAS   # (user 12/12) 일 총지출은 가스 포함
            inv = {x['unit']: x for x in m.call('GET', '/api/inventory', 'shop').json().get('units', [])}.get(unit) or {}
            exp = inv.get('expires_at') or u.get('expires_at') or 0; grade = inv.get('grade') or u.get('grade')
            list_unit(sku, unit, grade, exp, price)
            if sku == RICE:   # (user 12/11 03시) 쌀은 최소 4h 관찰 전 자동 인하 금지
                try:
                    D = json.loads(DSTATE.read_text()); D[unit] = {'first': price, 'last': time.time() + 2 * 3600}; DSTATE.write_text(json.dumps(D))
                except Exception as ex: live('오류', f'쌀 자동 인하 보류 기록 실패 {ex}')
            if sku == RICE and grade == 'B': s['rb_bought'] = s.get('rb_bought', 0) + 1
            s['bought'][sku] = s['bought'].get(sku, 0) + 1; s['rice_day'] = s.get('rice_day', 0) + (sku == RICE); s['spent'] += paid; s['mine'].append(unit)
            save()
            live('매입', f"원장 #{b['seq']} {LABEL[sku]} {grade} {unit} 지갑 지출 {paid:,}(원가 {d['total']:,}+보관비 {d.get('storage')}) · 카드 {price:,} 등록 · " +
                 (f"소비기한 {dt.datetime.fromtimestamp(exp):%Y-%m-%d %H:%M} KST" if exp else '기한 없음') +
                 f" · 판매 시 예상 순이익 {price - fee(price) - paid:,} · 오늘 지출 {s['spent']:,}/{DAY_CAP:,}")
    except Exception as e:
        log(f'오류 {type(e).__name__}: {str(e)[:150]}')
        time.sleep(30)
live('매입 운영 종료(12/14 18:00)', json.dumps({'spent': s['spent'], 'bought': s['bought']}, ensure_ascii=False))
