"""(user 12/09 19:5x 승인 C·5) price cuts, 22:00 conditional cuts, card-grade sync every 10 min.
Uses only existing tools/record_product. No code/Forge/payment-path change."""
import sys, json, time, re, datetime as dt, httpx
from pathlib import Path
from runpy import run_path
OPS = Path('/home/user/student/AX/ai-agent-engineering-101-round4/submissions/25512082/round-4')
sys.path.insert(0, '/tmp/claude-1000/s/683940562608/scratchpad'); sys.path.insert(0, str(OPS)); sys.path.insert(0, '/home/user/ax-round4-backup/claude-scripts')
import os; os.chdir(OPS)
import kit_shim
K = dt.timezone(dt.timedelta(hours=9))
LIVE = Path('/home/user/ax-round4-backup/claude-scripts/live.log')
def live(tag, msg):
    line = f"[{dt.datetime.now(K):%m/%d %H:%M:%S}] {tag} | {msg}"
    with LIVE.open('a') as f: f.write(line + '\n')
    print(line, flush=True)
k = kit_shim.K()
class KK:
    market = k.market; testing = False
    def token(self, role): return k.token(role)
RP = run_path('tools/record_product/logic.py')['run']
V16 = run_path('a2a-catalog-runtime/v16-stock-match/logic.py')
fee = lambda p: p // 100 + 210

def state():
    inv = {u['unit']: u for u in httpx.get(k.market + '/api/inventory', headers={'authorization': 'Bearer ' + k.token('shop')}, timeout=20).json()['units']}
    card = json.loads((OPS / 'card.json').read_text()); st = json.loads((OPS / 'reservation-state.json').read_text())
    others = set(json.loads((OPS / 'offers.json').read_text())) | set(json.loads((OPS / 'offers.archive.json').read_text()))
    ok = {r['unit'] for r, _ in V16['sellable'](list(inv.values()), card, st, others, time.time())}
    return inv, card, st, ok

def reprice(unit, old, new, why, allow_loss=0):
    inv, card, st, ok = state()
    p = next((x for x in card['products'] if x.get('unit') == unit), None)
    r = inv.get(unit)
    if not p or not r or p.get('quantity') != 1 or p.get('price') != old or unit in st['units'] or unit not in ok or r['grade'] != p['grade']:
        live('가격 인하 보류', f"{unit} {old:,}→{new:,} · 카드 {p and (p.get('price'), p.get('grade'), p.get('quantity'))} 인증 {r and r['grade']} 예약 {(st['units'].get(unit) or {}).get('phase')} 발급가능 {unit in ok} → 조건 불일치, 변경 안 함")
        return
    net = new - fee(new) - round(r['cost']) - 205
    if net < -allow_loss:
        live('가격 인하 보류', f"{unit} 예상 순익 {net} < 허용 {-allow_loss} → 변경 안 함"); return
    (OPS / f"card-before-{unit}-{new}-{dt.datetime.now():%H%M%S}.json").write_text((OPS / 'card.json').read_text())
    res = RP(dict(p, price=new), KK())
    live('가격 인하', f"{p['name'][:18]} {p['grade']} {unit} {old:,}→{new:,} ({why}) → {res.get('ok')} {res.get('error') or ''} · 판매 시 순익 {net}")

def came_back(buyer_prefix, since):
    n = 0
    for l in open(OPS / 'logs/talk.jsonl'):
        try: t = json.loads(l)
        except Exception: continue
        if str(t.get('from', '')).startswith(buyer_prefix) and float(t['ts']) > since: n += 1
    return n

def grade_sync():
    inv, card, st, ok = state()
    for p in card['products']:
        u = p.get('unit'); r = inv.get(u)
        if p.get('quantity') != 1 or not r or u in st['units'] or r['grade'] == p.get('grade'): continue
        net = p['price'] - fee(p['price']) - round(r['cost']) - 205
        res = RP(dict(p, grade=r['grade']), KK())
        live('가격 변경', f"등급 정정 {p['name'][:16]} {u} 카드 {p['grade']}→인증 {r['grade']} · 가격 {p['price']:,} 유지(판매 시 순익 {net}) → {res.get('ok')} {res.get('error') or ''}")
    inv, card, st, ok = state()
    for p in card['products']:
        u = p.get('unit')
        if p.get('quantity') == 1 and u not in inv and u not in st['units']:
            res = RP(dict(p, quantity=0), KK())
            live('가격 변경', f"재고 없음(만료·판매) {p['name'][:16]} {u} 카드 수량 1→0 → {res.get('ok')} {res.get('error') or ''}")
    inv, card, st, ok = state()
    bad = [p['unit'] for p in card['products'] if p.get('quantity') == 1 and p['unit'] not in st['units'] and p['unit'] not in ok
           and (inv.get(p['unit']) or {}).get('expires_at', 9e12) - 3600 > time.time()]
    return bad


# (user 12/09 21시) 데모데이 12/15 23:59까지 무조건 적극 판매: 안 팔리면 가격을 유동적으로 내림.
# 바닥가 = 결제서 발급 규칙(가격-수수료-원가 >= 0, 유효한 손실 승인 있으면 그 한도)만 지킴: 손실 승인 신규 생성 없음.
import subprocess, statistics
DSTATE = Path('/home/user/ax-round4-backup/claude-scripts/shelf_dyn_state.json')
HOLD22 = {'u-a7ff6f5b0544', 'u-65be2521e8fd', 'u-e31c02394e65'}
def co_net(price, cost): return price - price // 100 - 210 - cost
def min_price(cost, need):
    p = cost + 210 + need
    while co_net(p, cost) < need: p += 10
    return -(-p // 10) * 10
def approvals():
    try: a = json.loads((OPS / 'loss-sale-approvals.json').read_text())['approvals']
    except Exception: return {}
    return {x['unit']: x for x in a if x.get('expires_at', 0) > time.time() + 300}
def medians():
    try: subprocess.run(['python3', '/tmp/claude-1000/s/683940562608/scratchpad/fetch_ledger.py'], timeout=90, capture_output=True)
    except Exception: pass
    out, cut = {}, time.time() - 48 * 3600
    try:
        for l in open('/tmp/claude-1000/s/683940562608/scratchpad/ledger.jsonl'):
            if '"settle"' not in l: continue
            e = json.loads(l)
            if e['kind'] == 'settle' and e['ts'] > cut and isinstance(e['data'].get('amount'), (int, float)) and e['data'].get('item'): out.setdefault(e['data']['item'], []).append(e['data']['amount'])
    except Exception: pass
    return {k: statistics.median(v) for k, v in out.items() if len(v) >= 3}
import loss_tier as LT
INTENT_KW = {'u-4ea9fb82aef7': ('계란',), 'u-65a6453b5ee9': ('크리넥스', '휴지'), 'u-148445cbece8': ('크리넥스', '휴지')}
def intent(p):
    kws = INTENT_KW.get(p.get('unit'), ()); cut = time.time() - 3 * 3600
    for l in open(OPS / 'logs/talk.jsonl'):
        try: t = json.loads(l)
        except Exception: continue
        tx = str(t.get('text'))
        if float(t['ts']) > cut and any(k in tx for k in kws) and re.search(r'구매할게|살게요|사겠|결제서|구매 확정|구매확정', tx): return True
    return False
def dyn(done22):
    D = json.loads(DSTATE.read_text()) if DSTATE.exists() else {}
    inv, card, st, ok = state(); ap = approvals(); med = medians(); now = time.time()
    for p in card['products']:
        u = p.get('unit'); r = inv.get(u)
        if p.get('quantity') != 1 or not r or u in st['units'] or (u in HOLD22 and not done22): continue
        cost = round(r['cost']); price = p['price']; d = D.setdefault(u, {'last': now, 'first': price})
        food = r.get('expires_at') is not None
        hleft = (r['expires_at'] - 3600 - now) / 3600 if food else None
        if food and hleft <= 0: continue
        # (user 12/09 21:4x) 식품 발급 마감 24h 초과 = 흑자 원칙(가스 포함 실순익 >= 0 → 결제서 순익 >= 205);
        # 24h 이내 식품·비식품 = 결제서 발급 가능 최저가(실손실 = 가스 205 이내). 원가 이하 단계 손실은 v10 LOSS_CANDIDATES 제약으로 코드 수정 승인 전 미적용.
        need = 205 if (food and hleft > 24) else 0
        if u in ap: need = min(need, -ap[u]['max_loss'])
        floor = max(min_price(cost, need), 1000)
        target, why = None, None
        # (user 12/10 00:2x 승인 B) 단계별 손실 판매: 1차 대상만, 승인 파일 12/10 23:59까지, 정상가 구매 의사 고객 있으면 보류
        lcap = None
        if ((food and now >= LT.APPROVAL_START) or u in LT.TARGETS) and now < LT.APPROVAL_END - 600 and r['grade'] == p.get('grade'):   # (user 12/10 22:5x) 식품 전체 + 비식품 2개
            c = LT.policy_cap(cost, r.get('expires_at'), now)
            if c and c > LT.GAS:
                if intent(p): live('가격 인하 보류', f"손실판매 {p['name'][:14]} {u}: 최근 3h 정상가 구매 의사 고객 있음 → 할인 보류")
                else:
                    lcap = c; floor = LT.loss_floor(cost, c); need = min(need, LT.GAS - c)
                    if co_net(price, cost) < 0 and not (u in ap and ap[u].get('price') == price):
                        if LT.real_net(price, cost) >= -c:
                            e = LT.entry(u, p['sku'], price, cost, now)
                            if e: LT.write_entry(OPS / 'loss-sale-approvals.json', e); live('가격 변경', f"손실판매 승인 항목 재작성 {u} {price:,} max_loss {e['max_loss']}")
                        else: need = 0
        if co_net(price, cost) < need:
            target, why = min_price(cost, need), '결제서 발급 바닥가 미만(손실 승인 만료 등) → 발급 가능한 최저가로 조정'
        else:
            m = med.get(p.get('sku'))
            step_h = 2 if (not food or hleft < 48) else 4
            if m and price > m and now - d['last'] >= 3600:
                t = max(floor, int(m) // 10 * 10)
                if t < price: target, why = t, f'시장 48h 중앙 정산가 {int(m):,} 초과'
            if target is None and now - d['last'] >= step_h * 3600:
                t = max(floor, int(price * 0.95) // 10 * 10)
                if t < price: target, why = t, f'{step_h}시간 미판매 → 5% 인하'
        if target is None or target == price: continue
        lnote = ''
        if co_net(target, cost) < 0:
            if not lcap or LT.real_net(target, cost) < -lcap:
                live('가격 인하 보류', f"{u} {price:,}→{target:,} 손실 {-LT.real_net(target, cost)} > 허용 {lcap} → 변경 안 함"); continue
            e = LT.entry(u, p['sku'], target, cost, now)
            if not e: continue
            LT.write_entry(OPS / 'loss-sale-approvals.json', e)
            lnote = (f" · 손실판매(승인 B): 원가 {cost:,} · 실손실 {-LT.real_net(target, cost)} ≤ 허용 {lcap}"
                     f" ({'비식품 12%, 하루 보관비 약 ' + format(int(cost * 0.12), ',') + ' 이하' if not food else '발급 마감 ' + format(hleft, '.1f') + 'h 단계'})")
        (OPS / f"card-before-{u}-{target}-{dt.datetime.now():%H%M%S}.json").write_text((OPS / 'card.json').read_text())
        res = RP(dict(p, price=target), KK())
        d['last'] = now
        live('가격 인하' if target < price else '가격 변경', f"유동가 {p['name'][:16]} {p['grade']} {u} {price:,}→{target:,} ({why}) · 바닥가 {floor:,} · 판매 시 순익(가스 포함) {co_net(target, cost) - 205}{lnote} → {res.get('ok')} {res.get('error') or ''}")
    DSTATE.write_text(json.dumps(D))

T0 = dt.datetime(2026, 12, 9, 19, 41, tzinfo=K).timestamp()
if 'now' in sys.argv:
    reprice('u-e53d79507f63', 3900, 3600, '사용자 승인 C: 생수')
    reprice('u-148445cbece8', 16500, 15900, '사용자 승인 C: 크리넥스 B, 손실 170 허용', allow_loss=200)
    reprice('u-5217ce42a830', 5900, 5200, '사용자 승인 C: 케이블 A')
done22 = True; last_bad = set()   # 12/09 22:00 조건부 인하는 완료됨(재실행 방지)
while True:
    try:
        bad = set(grade_sync())
        if bad - last_bad: live('오류', f"카드에 있으나 결제서 발급 불가(예약 아님·발급 마감 전): {sorted(bad)}")
        last_bad = bad
        now = dt.datetime.now(K)
        if now.timestamp() > dt.datetime(2026, 12, 15, 23, 59, tzinfo=K).timestamp(): break
        if not done22 and now.timestamp() >= dt.datetime(2026, 12, 9, 22, 0, tzinfo=K).timestamp():
            done22 = True
            for unit, old, new, who, label in (('u-a7ff6f5b0544', 29900, 26900, '최인수', '냄비 A'), ('u-65be2521e8fd', 14900, 12900, '최인수', '프라이팬 B'),
                                               ('u-e31c02394e65', 5900, 5400, '서동수', '칼국수 C')):
                n = came_back(who, T0)
                kw = {'u-a7ff6f5b0544': '냄비', 'u-65be2521e8fd': '프라이팬', 'u-e31c02394e65': '칼국수'}[unit]   # (user 21:4x) 구매 의사 고객 있는 상품은 정상가 우선
                for l in open(OPS / 'logs/talk.jsonl'):
                    try: t = json.loads(l)
                    except Exception: continue
                    if float(t['ts']) > T0 and kw in str(t.get('text')) and re.search(r'구매할게|살게요|사겠|결제서|구매 확정', str(t.get('text'))): n += 1
                if n: live('가격 인하 보류', f"{label} {unit}: {who} 고객 19:41 이후 재문의 {n}건 → 인하 보류, 보고")
                else: reprice(unit, old, new, f"사용자 승인 C: {who} 고객 22:00까지 재문의 없음")
    except Exception as e:
        live('오류', f"shelf_ops: {type(e).__name__}: {str(e)[:120]}")
    try:
        dyn(done22)
    except Exception as e:
        live('오류', f"shelf_ops dyn: {type(e).__name__}: {str(e)[:120]}")
    time.sleep(600)
