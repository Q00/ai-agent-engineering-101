#!/usr/bin/env python3
"""HQ (11-25 21:30): the second split. The kit shows the branch manager 6,000 characters of a tool (permission, logic
and test together) and lets it write about 4,000 tokens, so a tool it can really read and re-forge is small: logic
under about 3,800 characters and a short test. This cuts the answering code into 20 such tools, one job each.

    python split_fine.py <shopagent_v19 dir> <out dir>

Functions and constants are copied by name from logic.py (ast). run() is cut at its own landmarks into desk ops,
intake (understand), checkout (quote) and replyform (compose); the price of a pick and the quote line are functions
of their own. shopagent loads the others' logic.py into one namespace, so names resolve as before.
"""
import ast, sys
from pathlib import Path

src_dir, out = Path(sys.argv[1]), Path(sys.argv[2])
S = (src_dir / "logic.py").read_text(encoding="utf-8")
L = S.split("\n")
T = ast.parse(S)
NODES = {}
for i, n in enumerate(T.body):
    end = T.body[i + 1].lineno - 1 if i + 1 < len(T.body) else len(L)
    name = getattr(n, "name", None) or (n.targets[0].id if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) else None)
    if name:
        NODES[name] = "\n".join(L[n.lineno - 1:end]).rstrip() + "\n"
take = lambda *names: "\n\n".join(NODES[n] for n in names) + "\n"
RUN = NODES["run"]


def cut(a, b):
    i = RUN.index(a)
    return RUN[i:RUN.index(b, i)]


OPS_STATUS = cut("    if args.get('op') == 'status'", "    if args.get('op') == 'leads'")
OPS_LEADS = cut("    if args.get('op') == 'leads'", "    if args.get('op') == 'shelf'")
OPS_SHELF = cut("    if args.get('op') == 'shelf'", "    settled = settled_count(kit)")
UNDERSTAND = cut("    settled = settled_count(kit)", "    # step 3: the reply in the fixed form")
COMPOSE = cut("    if missing:\n        when = ''", "    out = {'reply': reply, 'state': 'input_required'}")
PRE = RUN[:RUN.index("    if not getattr(kit, '_testing', False): write_live(lines, now)")]

HEAD = "import json, re, time, os, io, math, datetime, fcntl, httpx\n"
NEED = '''_M_{me} = True
globals().setdefault('TESTING', [False])


def _need(*mods):
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{{m}}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


{need}
'''
TOOLS = {}


def tool(name, team, doc, need, body, run, test, desc, perm=""):
    logic = f'"""{name} ({team}): {doc}"""\n' + HEAD + NEED.format(me=name, need=f"_need({', '.join(repr(x) for x in need)})" if need else "") + body.rstrip() + "\n\n\n" + run
    TOOLS[name] = (logic, test, f"name: {name}\ndescription: {team}. {desc}\npermission:\n{perm}  timeout: 30\nlogic: logic.py\ntest: test.py\nversion: 1\n")


INFO = "def run(args, kit):\n    return {'ok': True, 'tool': '%s', 'has': [%s]}\n"

tool("price", "재경", "what a unit may cost: floor, market price, promo, haggle cap.\n", [],
     take("GAS_SHARE", "promo_price", "haggle_price", "exp_epoch", "ratios", "load_prices", "dyn_ref", "dyn_price"),
     '''def run(args, kit):
    """{listed, cost, grade, sku?} -> the floor and the price the shop would quote now."""
    listed, cost, g = int(args.get('listed', 0)), int(args.get('cost', 0)), str(args.get('grade', 'B')).upper()
    if not listed or not cost or g not in ('A', 'B', 'C'): return {'ok': False, 'error': 'listed, cost, grade'}
    now, rr = int(time.time()), ratios()
    floor = min(listed, math.ceil((cost * 1.10 + 210 + GAS_SHARE) / .99))
    ref = dyn_ref(load_prices(), str(args.get('sku', '')), g, rr, now)
    price, hold = dyn_price(listed, floor, int(listed * rr[g]), ref)
    return {'ok': True, 'floor': floor, 'market_ref': ref, 'price': price, 'held_at_floor': hold}
''', '''import time


def test(run, kit):
    g = run.__globals__; now = int(time.time()); rr = {'A': .85, 'B': .73, 'C': .58}
    fresh = {'updated_at': now - 60, 'skus': {'s': {'A': {'min': 8000, 'median': 9000, 'n': 3}}}}
    assert g['dyn_ref'](fresh, 's', 'A', rr, now) == 9000.0                    # the median, not the minimum
    assert g['dyn_ref']({'updated_at': now - 7200, 'skus': fresh['skus']}, 's', 'A', rr, now) is None   # a stale sheet
    assert g['dyn_price'](10000, 3000, 8500, 8000.0) == (7760, False)          # 3% under the reference
    assert g['dyn_price'](10000, 8000, 8500, 8000.0) == (8000, True)           # never under the floor
    assert g['dyn_price'](7000, 3000, 5000, 8000.0) == (7000, False)           # never over list
    assert g['promo_price'](10000, 3000, 0) == 9000 and g['promo_price'](10000, 3000, 3) == 10000
    assert g['haggle_price'](10000, 3000, 50) == 9500 and g['haggle_price'](10000, 9800, 5) == 9800
    r = run({'listed': 10000, 'cost': 5000, 'grade': 'B'}, kit)
    assert r['ok'] and r['floor'] <= r['price'] <= 10000
''', "하한(원가×1.10+수수료+가스비), 시세(같은 등급 중앙값 −3%), 프로모션, 흥정 5% 상한. args: listed, cost, grade, sku")

tool("shelf", "재경·SCM", "the sellable stock as lines, one per SKU and grade; clearance under 12 h; warranty hours.\n", ["price"],
     take("shelf", "for_clerk", "warranty"), INFO % ("shelf", "'shelf', 'for_clerk', 'warranty'"), '''import time, math


def test(run, kit):
    g = run.__globals__; t = time.time()
    u = lambda i, sku, g_, exp: {'unit': i, 'sku': sku, 'name': sku, 'list_price': 12000, 'cost': 6000, 'grade': g_, 'expires_at': exp, 'cert': 'c'}
    lines = g['shelf']([u('u1', 'egg', 'B', t + 86400 * 3), u('u2', 'fish', 'C', t + 5 * 3600), u('u3', 'old', 'C', t - 10), u('u4', 'egg', 'B', t + 86400)], {'u4'}, int(t))
    by = {ln['sku']: ln for ln in lines}
    assert set(by) == {'egg', 'fish'} and len(by['egg']['units']) == 1         # expired and reserved units are not on the shelf
    assert by['egg']['units'][0]['price'] >= math.ceil((6000 * 1.10 + 210 + 103) / .99)
    assert by['fish']['units'][0]['clear'] and by['fish']['units'][0]['price'] == 3000   # under 6 h: half of cost
    assert g['for_clerk'](lines)[0]['count'] == 1 and g['warranty']({'hours': 5}) == 5 and g['warranty']({'hours': 99}) == 24
''', "진열 재고(SKU·등급별 한 줄), 기한 12시간 미만 떨이, 보증 시간. args: 없음")

tool("townday", "재경", "payday and market day from the customers' calendar, and the discount for them.\n", [],
     take("town_event"), '''def run(args, kit):
    pct, name = town_event(kit)
    return {'ok': True, 'event': name, 'discount_pct': pct}
''', '''def test(run, kit):
    import httpx
    g = run.__globals__; old = httpx.get
    class K: market = 'https://m.example'
    class V:
        def __init__(s, d): s.d = d
        def json(s): return s.d
    try:
        g['TESTING'][0] = True
        httpx.get = lambda *a, **k: V({'payday': True, 'market_day': True}); assert g['town_event'](K) == (7, '월급날·장날')
        httpx.get = lambda *a, **k: V({'payday': False, 'market_day': True}); assert g['town_event'](K) == (3, '장날')
        httpx.get = lambda *a, **k: V({'payday': False, 'market_day': False}); assert g['town_event'](K)[0] == 0
    finally:
        httpx.get = old; g['TESTING'][0] = False
''', "월급날 5%, 장날 3%, 겹치면 7% (시장 /api/village). args: 없음", "  network: [market.ourolabs.ai]\n  write: [data/village_cache.json]\n")

tool("words", "세일즈", "the word lists: synonyms, routine phrases, and the words that send a message to a manager.\n", [],
     take("MULTI", "STOP", "SYN", "NOISE", "TO_MODEL", "ROUTINE", "keywords", "routine"), '''def run(args, kit):
    text = str(args.get('text', '')); rest = routine(text)
    return {'ok': True, 'rest': rest, 'goes_to_manager': bool(len(rest) > 45 or any(w in rest for w in TO_MODEL) or MULTI.search(rest))}
''', '''def test(run, kit):
    g = run.__globals__
    assert '계란' in g['keywords']('한계란 무항생제 유정란 20구')[0] and '20구' in g['keywords']('한계란 무항생제 유정란 20구')
    assert len(g['routine']('안녕하세요. 실제 등급, 소비기한, 현재 가격을 확인해 주시고 서명된 checkout_jwt도 보내주세요.')) <= 8   # routine phrases leave almost nothing
    assert run({'text': '계란 있어요?'}, kit)['goes_to_manager'] is False
    assert run({'text': '오늘 저녁 반찬 추천해 주세요'}, kit)['goes_to_manager'] is True
    assert run({'text': '계란이랑 두부 주세요'}, kit)['goes_to_manager'] is True          # several items
''', "동의어, 의례적 문구, 점장에게 보낼 말의 단어 목록. args: text")

tool("match", "세일즈", "which stock a customer's words name, and the plain question code may answer at once.\n", ["words"],
     take("match_lines", "rule_pick"), INFO % ("match", "'match_lines', 'rule_pick'"), '''def test(run, kit):
    g = run.__globals__
    water = [{'id': 'i1', 'sku': 'w', 'name': '몽베스트 생수 2L', 'grade': 'A', 'units': [{'hours': 500, 'price': 3000}]}]
    assert g['match_lines']('취나물 얼마예요?', water) == {} and g['match_lines']('물 있어요?', water)   # 물 in 취나물 is not 생수
    fish = [{'id': 'i1', 'sku': 'f', 'name': '손질 가자미 1팩 (400g 내외)', 'grade': 'B', 'units': [{'hours': 10, 'price': 7000}]}]
    assert g['match_lines']('명란젓 400g 미만 포장', fish) == {} and g['match_lines']('생선 있어요?', fish)   # a size alone is not a product
    egg = [{'id': 'i1', 'sku': 'e', 'name': '한계란 유정란 20구', 'grade': 'B', 'units': [{'hours': 60, 'price': 8000}]},
           {'id': 'i2', 'sku': 'e', 'name': '한계란 유정란 20구', 'grade': 'C', 'units': [{'hours': 20, 'price': 6000}]}]
    assert [ln['grade'] for ln in g['rule_pick']('계란 있어요?', egg, None)] == ['B']      # A/B before C
    assert g['rule_pick']('계란 있어요?', egg, [{'them': '아까'}]) is None and g['rule_pick']('귀리 있나요?', [], None) is None
    assert g['rule_pick']('계란 중 C등급은 제외하고 소량 포장으로 알려주세요', egg, None) is None
''', "손님 말이 어느 재고를 가리키는지, 코드가 바로 답할 단순 문의인지. args: 없음")

tool("clerkprompt", "세일즈", "what the two manager models are told (SYSTEM) and who owns which product family.\n", [],
     take("CLERKS", "managers", "SYSTEM"), '''def run(args, kit):
    return {'ok': True, 'managers': [{'name': n, 'port': p, 'families': list(f)} for p, n, f in managers()], 'prompt_chars': len(SYSTEM)}
''', '''def test(run, kit):
    g = run.__globals__
    assert '{who}' in g['SYSTEM'] and 'JSON' in g['SYSTEM'] and 'pick' in g['SYSTEM'] and 'missing' in g['SYSTEM']
    assert g['SYSTEM'].format(who='점장1')                                        # the braces of the JSON example are escaped
    r = run({}, kit)
    assert len(r['managers']) >= 2 and all(m['port'] in (9001, 9002) for m in r['managers'])
''', "점장1·점장2에게 주는 지침(SYSTEM)과 품목군 배정(hq/managers.json). args: 없음")

tool("clerkcall", "세일즈", "calls a free manager model with the customer's words and the stock list; parses its JSON.\n", ["clerkprompt"],
     take("parse_json", "clerk_order", "ask_clerk"), '''def run(args, kit):
    return {'ok': True, 'order_for_text': [n for _, n, _ in clerk_order(str(args.get('text', '')))]}
''', '''def test(run, kit):
    g = run.__globals__
    assert g['parse_json']('말 {"a": 1} 끝') == {'a': 1} and g['parse_json']('없음') is None
    assert g['parse_json']('```json\\n{"intent": "buy", "pick": ["i1"]}\\n```')['pick'] == ['i1']
    order = run({'text': '고등어 있어요?'}, kit)['order_for_text']
    owner = [n for p, n, f in g['managers']() if '고등어' in f]
    assert len(order) >= 2 and (not owner or order[0] == owner[0])                # the family's owner is tried first
''', "점장 모델 호출(바쁜 점장은 건너뜀)과 답 해석. args: text", "  network: [127.0.0.1]\n  write: [data/clerk-9001.lock, data/clerk-9002.lock]\n")

tool("sales", "리뷰·VIP", "our settled sales from the public ledger (every URL this shop has had) and the regulars' discount.\n", [],
     take("is_ours", "settled_count", "regular_pct"), '''def run(args, kit):
    pct, n = regular_pct(str(args.get('customer', '')))
    return {'ok': True, 'purchases': n, 'regular_discount_pct': pct}
''', '''def test(run, kit):
    g = run.__globals__
    assert g['is_ours']({'shop': 'https://x.example/'}, '아마-ZONE', 'https://x.example')
    assert g['is_ours']({'shop': '아마-ZONE'}, '아마-ZONE', None) and not g['is_ours']({'shop': 'https://y'}, '아마-ZONE', 'https://x')
    assert g['is_ours']({'shop': 'https://old.example'}, '아마-ZONE', ['https://new.example', 'https://old.example/'])   # an earlier tunnel URL
    assert run({'customer': '처음 온 손님-zz'}, kit) == {'ok': True, 'purchases': 0, 'regular_discount_pct': 0}
''', "원장에서 센 우리 판매 수, 단골 할인(다시 사면 3%, 세 번째부터 5%). args: customer", "  network: [market.ourolabs.ai]\n  write: [data/settle_state.json]\n")

tool("carenotes", "CS", "care notes: what we promised or got wrong for a customer, kept by name and shown once.\n", [],
     take("SPEC", "spec_gap", "care_add", "care_for"), '''def run(args, kit):
    notes, _ = care_for(str(args.get('customer', '')), int(time.time()))
    return {'ok': True, 'open_notes': [{k: n.get(k) for k in ('kind', 'wanted', 'item', 'spec_gap', 'amount')} for n in notes]}
''', '''def test(run, kit):
    g = run.__globals__
    assert g['spec_gap']('우포 계란 60구는 재고가 없고', '한계란 유정란 20구') == '60구 / 20구'
    assert g['spec_gap']('계란 20구를 찾았는데', '한계란 유정란 20구') is None and g['spec_gap']('계란 있나요', '한계란 유정란 20구') is None
    assert run({'customer': '처음 온 손님-zz'}, kit) == {'ok': True, 'open_notes': []}
''', "케어 메모(약속·불편)를 손님 이름으로 기록하고 한 번만 보여 준다. args: customer", "  write: [data/care.json, data/care_seen.json]\n")

tool("carelines", "CS", "what an answer says first to a customer who has a care note: the promise kept, the apology, the refund.\n", ["match", "carenotes"],
     take("care_lines"), INFO % ("carelines", "'care_lines'"), '''def test(run, kit):
    g = run.__globals__
    L = [{'id': 'i1', 'sku': 'egg', 'name': '한계란 유정란 20구', 'grade': 'B', 'units': [{'hours': 50, 'price': 8000}]}]
    c = g['care_lines']('이태식-c58c', [{'kind': 'lead', 'wanted': '계란', 'item': '한계란 유정란 20구', 'sku': 'egg', 'spec_gap': '60구 / 20구'}], L, None)
    assert '이태식님' in c[0] and '규격과 다릅니다' in c[0]
    c = g['care_lines']('이태식-c58c', [{'kind': 'lead', 'wanted': '계란', 'item': '한계란 유정란 20구', 'sku': 'egg'}], [], None)
    assert '다른 분께 팔렸습니다' in c[0] and '죄송' in c[0]                         # it sold out since
    assert '고쳤습니다' in g['care_lines']('김은선-6a20', [{'kind': 'payment_failed'}], [], None)[0]
    assert '7,895크레딧은 환불' in g['care_lines']('최규환-d79a', [{'kind': 'refunded', 'amount': 7895, 'tx_hash': '0xbb46edddd4'}], [], None)[0]
    assert '지금은 있습니다' in g['care_lines']('경병권-eb34', [{'kind': 'missing', 'wanted': ['계란']}], L, None)[0]
''', "케어 메모가 있는 손님에게 답장 첫 줄에서 할 말(안내한 물건, 규격 차이, 사과, 환불). args: 없음")

tool("vip", "VIP", "the VIP mark and the memo a manager sees about a returning customer.\n", [],
     take("vip_of", "customer_memo"), '''def run(args, kit):
    who = str(args.get('customer', ''))
    return {'ok': True, 'vip': vip_of(who), 'memo': customer_memo(who)}
''', '''def test(run, kit):
    r = run({'customer': '한 번도 안 온 손님-zz'}, kit)
    assert r == {'ok': True, 'vip': None, 'memo': ''}                             # nothing on file: nothing invented
''', "VIP 표시(구매 상위 20% 또는 구매 후기)와 점장이 보는 손님 메모(data/customers.json). args: customer")

tool("discounts", "재경", "the price of one pick for this customer: opening promo, haggle, regular, payday / market day.\n", ["price"],
     '''def price_of(c, k, u):
    """Pick number k (unit u) for the answer c -> (price, which discounts took hold). Never under the unit's floor; a
    clearance unit gets no regular or event discount; the opening promo is for the first pick only."""
    price, first = u['price'], (k == 0)
    if c['promo'] and first: price = promo_price(price, u['floor'], c['settled'])
    took = {'promo': bool(c['promo'] and first and price < u['price']), 'haggle': bool(c['pct']), 'regular': False, 'event': False}
    if c['pct']: price = haggle_price(price, u['floor'], c['pct'])
    for key, pct in (('regular', c['rpct']), ('event', c['epct'])):
        if pct and not u.get('clear'):
            was, price = price, max(u['floor'], int(price * (1 - pct / 100)))
            took[key] = price < was
    return int(price), took
''', INFO % ("discounts", "'price_of'"), '''def test(run, kit):
    g = run.__globals__
    c = {'promo': False, 'settled': 3, 'pct': 5, 'rpct': 3, 'epct': 3}
    p, took = g['price_of'](c, 0, {'price': 8000, 'floor': 3000})
    assert p == int(int(int(8000 * .95) * .97) * .97) and took == {'promo': False, 'haggle': True, 'regular': True, 'event': True}
    p, took = g['price_of']({**c, 'pct': 0}, 0, {'price': 8000, 'floor': 8000})
    assert p == 8000 and not took['regular'] and not took['event']               # at the floor: no discount, and none is claimed
    p, took = g['price_of']({**c, 'pct': 0}, 0, {'price': 3000, 'floor': 1000, 'clear': True})
    assert p == 3000                                                              # a clearance unit is not discounted again
    p, took = g['price_of']({'promo': True, 'settled': 0, 'pct': 0, 'rpct': 0, 'epct': 0}, 1, {'price': 8000, 'floor': 3000})
    assert p == 8000 and not took['promo']                                        # the promo is for the first pick
''', "한 상품의 이 손님 가격: 오픈 프로모션, 흥정, 단골, 월급날·장날 할인(하한 아래로는 안 내림). args: 없음")

tool("quoteline", "세일즈", "the line a customer reads for a quote: name, certified grade, shelf life, price, and the notes.\n", [],
     take("line_text") + '''

def quote_line(c, k, ln, u, price, took):
    """The quote line of pick k, with what applies to it (C grade, clearance, discounts) said in words."""
    note = ''
    if ln['grade'] == 'C': note += ' (A·B등급은 지금 없어 C등급으로 안내드립니다. 기한이 짧습니다)' if not any(
        x['sku'] == ln['sku'] and x['grade'] in ('A', 'B') for x in c['lines']) else ' (C등급: 기한이 짧은 대신 쌉니다)'
    if u.get('clear'): note += ' (기한 임박 떨이: 오늘 드실 분께 원가 아래로 드립니다)'
    if took['promo']: note += ' · 오픈 기념 10% 할인 적용'
    if took['haggle']: note += f' · 흥정 {c["pct"]:g}% 적용'
    if took['regular']: note += f' · 단골 {c["rpct"]}% 할인 적용'
    if took['event']: note += f' · {c["ename"]} 특가 {c["epct"]}% 적용'
    line = line_text(ln['name'], ln['grade'], u['hours'], price, f' · 지금 재고 {len(ln["units"])}개' + note)
    return line if not k else line.replace(' · 결제서 드립니다', ' · 5분간 잡아 두었습니다')
''', '''def run(args, kit):
    try: return {'ok': True, 'line': line_text(str(args['name']), str(args['grade']), args.get('hours'), int(args['price']))}
    except (KeyError, ValueError, TypeError): return {'ok': False, 'error': 'name, grade, price'}
''', '''def test(run, kit):
    g = run.__globals__
    line = g['line_text']('한계란 유정란 20구', 'B', 60, 8429)
    for must in ('한계란 유정란 20구', '시장 인증 B등급', '남은 기한 60시간', '8,429크레딧', '결제서'):   # what a customer needs to buy
        assert must in line, must
    ln = {'sku': 'k', 'name': '총각김치', 'grade': 'C', 'units': [{}, {}]}
    c = {'lines': [ln], 'pct': 0, 'rpct': 3, 'epct': 0, 'ename': ''}
    took = {'promo': False, 'haggle': False, 'regular': True, 'event': False}
    a = g['quote_line'](c, 0, ln, {'hours': 20, 'clear': False}, 9000, took)
    assert 'A·B등급은 지금 없어' in a and '단골 3% 할인 적용' in a and '지금 재고 2개' in a and '결제서 드립니다' in a
    assert '5분간 잡아 두었습니다' in g['quote_line'](c, 1, ln, {'hours': 20}, 9000, took)    # the second pick is held, not signed
''', "손님이 읽는 견적 줄(상품명·시장 인증 등급·남은 기한·가격)과 덧붙는 말. args: name, grade, hours, price")

tool("checkout", "세일즈", "turns picks into quotes: a 5-minute reservation, the books, and one short signed checkout an answer.\n", ["discounts", "quoteline", "shelf"],
     '''def quote(c):
    """Step 2 of an answer. One checkout an answer: a customer who must choose among several copies one, and a copied
    checkout breaks its signature. The other picks are held and get theirs when asked for by name."""
    picks, kit, args, now, dry = c['picks'], c['kit'], c['args'], c['now'], c['dry']
    options, body, any_event = [], [], []
    with (io.StringIO() if dry else open('data/book.jsonl', 'a', encoding='utf-8')) as f:
        w = lambda rec: f.write(json.dumps(rec, ensure_ascii=False) + '\\n')
        for k, (ln, u) in enumerate(picks):
            price, took = price_of(c, k, u)
            q = f'q{now}{u["unit"][-6:]}'                 # short ids keep the checkout short
            w({'type': 'quote', 'ts': now, 'quote_id': q, 'sku': ln['sku'], 'unit': u['unit'], 'price': price, 'expires_at': now + 300,
               'ref': u['ref'], 'promo': took['promo'], 'nth': c['nth'], 'haggle_pct': c['pct'], 'from': args.get('claimed_from'), 'task': args.get('task_id')})
            w({'type': 'reservation', 'quote_id': q, 'unit': u['unit'], 'reserved_until': now + 300})
            if u['hold']: w({'type': 'price_hold', 'sku': ln['sku'], 'unit': u['unit'], 'grade': ln['grade'], 'ref': u['ref'], 'price': price, 'ts': now})
            jwt = None if k else 'DRY-RUN' if dry else kit.sign_jwt(
                {'id': q, 'shop': '아마-ZONE', 'shop_url': kit.shop_url, 'item': ln['sku'], 'price': price, 'task': q, 'currency': 'credits',
                 'iat': now, 'unit': u['unit'], 'claim': ln['grade'], 'warranty_hours': warranty(u)}, 'shop')
            options.append({'checkout_jwt': jwt, 'quote_id': q, 'item': ln['sku'], 'name': ln['name'], 'unit': u['unit'], 'price': price,
                            'claim': ln['grade'], 'hours_left': u['hours'], 'expires_at': now + 300, 'promo': took['promo'],
                            'warranty_hours': warranty(u), 'grade_note': '등급은 결제서(claim)에 적혀 있고 시장이 정산할 때 확인해 기록합니다.'})
            body.append('- ' + quote_line(c, k, ln, u, price, took))
            if took['event']: any_event.append(1)
        if c['pct'] and picks: w({'type': 'haggle', 'task': args.get('task_id'), 'pct': c['pct'], 'ts': now})
    c['options'], c['body'], c['any_event'] = options, body, any_event
''', INFO % ("checkout", "'quote'"), '''import time


def test(run, kit):
    g = run.__globals__; now = int(time.time())
    u = lambda i, price: {'unit': f'test-{i}-{now}', 'price': price, 'floor': 3000, 'hours': 60, 'hold': False, 'ref': None, 'cert': 'c'}
    ln1 = {'id': 'i1', 'sku': 'egg', 'name': '한계란 유정란 20구', 'grade': 'B', 'units': [u(1, 8000)]}
    ln2 = {'id': 'i2', 'sku': 'kim', 'name': '총각김치 2kg', 'grade': 'A', 'units': [u(2, 10000)]}
    c = {'picks': [(ln1, ln1['units'][0]), (ln2, ln2['units'][0])], 'lines': [ln1, ln2], 'kit': kit, 'args': {'claimed_from': '운영자-점검'},
         'now': now, 'dry': True, 'promo': False, 'settled': 3, 'nth': 4, 'pct': 5, 'rpct': 0, 'epct': 3, 'ename': '장날'}
    g['quote'](c)                                                                 # dry: nothing is reserved, booked or signed
    o = c['options']
    assert o[0]['checkout_jwt'] == 'DRY-RUN' and o[1]['checkout_jwt'] is None     # one checkout an answer
    assert o[0]['price'] == int(int(8000 * .95) * .97) and type(o[0]['price']) is int and 'cert' not in o[0]
    assert o[0]['warranty_hours'] == 24 and '결제서 드립니다' in c['body'][0] and '5분간 잡아 두었습니다' in c['body'][1] and c['any_event']
''', "견적: 5분 예약, 장부, 서명한 결제서(답장당 하나, 짧게). args: 없음", "  write: [data/book.jsonl]\n  identity: [shop]\n  wallet: [sign_jwt]\n  pay_limit: 0\n")

tool("card", "상품DP", "the text on the shop's card, kept as the owner set it.\n", [],
     take("DESC", "write_card"), '''def run(args, kit):
    return {'ok': True, 'card_text': DESC}
''', '''def test(run, kit):
    d = run({}, kit)['card_text']
    assert '집밥 재료 전문' in d and '② 다른 가게의 최근 거래가' in d and '⑥ 오픈 기념 특가 찬스' in d
''', "가게 카드 문구(DESC). args: 없음", "  write: [card.json]\n")

tool("live", "감사", "records: one line per enquiry (data/visits.jsonl) and the mini app's live numbers (app/live.json).\n", [],
     take("visit", "write_live"), INFO % ("live", "'visit', 'write_live'"), '''def test(run, kit):
    g = run.__globals__
    g['TESTING'][0] = True
    try: assert g['visit']({'ts': 1, 'from': 'test'}) is None                    # a test leaves no record that looks like a customer
    finally: g['TESTING'][0] = False
    assert run({}, kit)['ok']
''', "문의 기록(data/visits.jsonl)과 미니앱 실시간 숫자(app/live.json). args: 없음", "  write: [data/visits.jsonl, app/live.json]\n")

tool("leads", "리뷰·CS", "customers who wrote that they could not find something we have: one forum line each, never more people than units.\n", ["match", "carenotes"],
     "def leads_op(args, kit, lines, now):\n    \"\"\"shopagent {\"op\": \"leads\"}: a line for each such customer, and a care note of what we told them.\"\"\"\n"
     + OPS_LEADS.replace("    if args.get('op') == 'leads':", "    if True:", 1),
     INFO % ("leads", "'leads_op'"), '''def test(run, kit):
    g = run.__globals__
    g['TESTING'][0] = True
    try: r = g['leads_op']({'op': 'leads'}, kit, [], 0)
    finally: g['TESTING'][0] = False
    assert r['leads'] == [] and 'how' in r                                        # an empty shelf answers nobody
''', "못 구했다고 쓴 손님에게 올릴 답글 한 줄씩(재고 수만큼만), 안내 내용은 케어 메모로. args: 없음", "  write: [data/leads_done.json, data/care.json]\n")

tool("deskops", "게시·보고", "the ops on the shop tool: status (sales from the ledger), shelf (stock and a ready forum post), leads.\n", ["words", "shelf", "townday", "sales", "leads"],
     take("shelf_post") + "\n\ndef desk_op(args, kit, lines, now):\n    \"\"\"None when args name no op; else the op's result.\"\"\"\n"
     + OPS_STATUS + "    if args.get('op') == 'leads': return leads_op(args, kit, lines, now)\n" + OPS_SHELF + "    return None\n",
     INFO % ("deskops", "'desk_op', 'shelf_post'"), '''import time


def test(run, kit):
    g = run.__globals__; now = int(time.time())
    lines = [{'id': 'i1', 'sku': 'oat', 'name': '특 귀리 2kg', 'grade': 'A', 'units': [{'unit': 'u1', 'price': 2000, 'floor': 1500, 'hours': 500, 'hold': False, 'ref': None, 'cert': 'c'}]}]
    assert g['desk_op']({'text': '귀리 있어요?'}, kit, lines, now) is None           # not an op: the answer goes on
    post = g['shelf_post'](lines, now, 0, '')
    assert post.startswith('아마-ZONE') and '귀리' in post[:240] and '2,000' in post[:240] and 'buy에 아마-ZONE' in post[:240]   # a customer sees 240 characters
    assert g['shelf_post'](lines, now, 3, '장날').startswith('[장날 특가 3%]')
''', "shopagent의 op: status(원장 판매 수), shelf(재고와 바로 올릴 게시글), leads. args: 없음", "  network: [market.ourolabs.ai]\n  write: [data/settle_state.json, data/village_cache.json, data/leads_done.json, data/care.json]\n")

tool("intake", "세일즈", "step 1 of an answer: what the customer wants. Rules, else a manager model, else the shelf by code.\n",
     ["shelf", "townday", "match", "clerkcall", "sales", "carenotes", "carelines", "vip", "live"],
     '''def understand(c):
    """Returns {'defer': True} for a complaint, else None, and fills c: d, who, step, picks, missing, vip and the discounts."""
    t, now, args, kit, lines, log, dry, haggled, next_open = c['t'], c['now'], c['args'], c['kit'], c['lines'], c['log'], c['dry'], c['haggled'], c['next_open']
''' + UNDERSTAND + "    c.update(d=d, who=who, step=step, picks=picks, missing=missing, vip=vip, settled=settled, nth=nth, promo=promo, pct=pct,\n"
     "             rpct=rpct, bought=bought, epct=epct, ename=ename, cnotes=cnotes, cseen=cseen, clines=clines)\n    return None\n",
     INFO % ("intake", "'understand'"), '''import time


def test(run, kit):
    import httpx
    g = run.__globals__; old = httpx.get
    class V:
        status_code = 200
        def json(s): return {}
    httpx.get = lambda *a, **k: V()                                               # no ledger, no calendar: no promo, no event
    ln = {'id': 'i1', 'sku': 'egg', 'name': '한계란 유정란 20구', 'grade': 'B', 'units': [{'unit': 'u1', 'price': 8000, 'floor': 3000, 'hours': 60}]}
    c = {'t': '계란 있어요?', 'now': int(time.time()), 'args': {'text': '계란 있어요?', 'claimed_from': '운영자-점검'}, 'kit': kit, 'lines': [ln],
         'log': {}, 'dry': True, 'haggled': False, 'next_open': None}
    try:
        g['TESTING'][0] = True
        assert g['understand'](c) is None
    finally:
        httpx.get = old; g['TESTING'][0] = False
    assert c['step'] == 'rule' and c['picks'][0][0]['sku'] == 'egg' and c['missing'] == [] and c['pct'] == 0 and c['vip'] is None
''', "응대 1단계(understand): 규칙 → 점장 모델 → 재고 검색. args: 없음",
     "  network: [market.ourolabs.ai, 127.0.0.1]\n")

tool("replyform", "세일즈", "step 3 of an answer: the reply in its fixed form.\n", ["quoteline", "carenotes"],
     '''def compose(c):
    """What we owe this customer first, then the quote lines, what we do not have, a manager's sentence, how to pay."""
    t, now, args, lines, dry, next_open = c['t'], c['now'], c['args'], c['lines'], c['dry'], c['next_open']
    d, missing, options, body, any_event, vip = c['d'], c['missing'], c['options'], c['body'], c['any_event'], c['vip']
    nth, rpct, bought, epct, ename, clines, cnotes, cseen = c['nth'], c['rpct'], c['bought'], c['epct'], c['ename'], c['clines'], c['cnotes'], c['cseen']
''' + COMPOSE + "    c['body'] = body\n    return reply\n",
     INFO % ("replyform", "'compose'"), '''def test(run, kit):
    g = run.__globals__
    o = {'name': '한계란 유정란 20구', 'claim': 'B', 'warranty_hours': 24, 'promo': False}
    c = {'t': '계란', 'now': 0, 'args': {'claimed_from': '운영자-점검'}, 'lines': [], 'dry': True, 'next_open': None, 'd': {'advice': '냉장 보관하세요.'},
         'missing': ['두부'], 'options': [o], 'body': ['- 견적 줄'], 'any_event': [], 'vip': None, 'nth': 5, 'rpct': 0, 'bought': 0, 'epct': 0, 'ename': '',
         'clines': ['최규환님, 환불해 드렸습니다.'], 'cnotes': [], 'cseen': set()}
    g['TESTING'][0] = True
    try: r = g['compose'](c)
    finally: g['TESTING'][0] = False
    assert r.startswith('최규환님, 환불해 드렸습니다.')                              # what we owe this customer comes first
    assert '- 견적 줄' in r and '두부: 지금 재고에 없습니다' in r and '냉장 보관하세요.' in r and '보증은 구매 후 24시간' in r and 'buy에 가게 이름' in r
''', "응대 3단계(compose): 정해진 틀의 답장(먼저 챙길 말, 견적 줄, 없는 품목, 점장의 한마디, 결제 방법). args: 없음",
     "  write: [data/asks.jsonl, data/care.json, data/care_seen.json]\n")

ALL = ["price", "shelf", "townday", "words", "match", "clerkprompt", "clerkcall", "sales", "carenotes", "carelines", "vip", "discounts",
       "quoteline", "checkout", "card", "live", "leads", "deskops", "intake", "replyform"]
agent = ('"""shopagent (응대 틀): the shop\'s A2A handler. An answer is three steps over one dict: understand (intake), quote\n'
         '(checkout), compose (replyform). It loads 20 small tools into this namespace, one job each, so that the branch manager\n'
         'can read and re-forge any of them. v1-v18 by the agent, v19-v43 one HQ file, split by HQ on 11-25.\n"""\n' + HEAD
         + NEED.format(me="shopagent", need="_need(" + ", ".join(repr(x) for x in ALL) + ")")
         + PRE + "    if not getattr(kit, '_testing', False): write_live(lines, now)   # the mini app's numbers\n" + '''    op = desk_op(args, kit, lines, now)
    if op is not None: return op
    c = {'t': t, 'now': now, 'args': args, 'kit': kit, 'lines': lines, 'log': log, 'dry': dry, 'haggled': haggled, 'next_open': next_open}
    if understand(c): return {'defer': True}
    quote(c)
    reply = compose(c)
    options, missing = c['options'], c['missing']
    # A quote closes the task: on an open task the kit keeps earlier artifacts and a customer's kit pays the FIRST checkout
    # it finds (11-25: two customers paid an already sold checkout again). A reply without a checkout stays open.
    out = {'reply': reply, 'state': 'completed' if options else 'input_required'}
    if options: out['data'] = options[0]
    if dry: log['from'] = '운영자-점검'
    visit({**log, 'step': c['step'], 'clerk': c['who'], 'intent': c['d'].get('intent'), 'result': 'quoted' if options else ('missing' if missing else 'talked'),
           'picks': [(o['name'][:20], o['claim'], o['price']) for o in options], 'missing': missing, 'reply': reply[:600]})
    if not getattr(kit, '_testing', False): write_live(lines, now)
    return out
''')
out.mkdir(parents=True, exist_ok=True)
sizes = {}
for name, (logic, test, perm) in TOOLS.items():
    d = out / name; d.mkdir(exist_ok=True)
    compile(logic, name, "exec"); compile(test, name + "_test", "exec")
    (d / "logic.py").write_text(logic, encoding="utf-8"); (d / "test.py").write_text(test, encoding="utf-8"); (d / "permission.yml").write_text(perm, encoding="utf-8")
    seen = len(__import__("json").dumps({"permission.yml": perm, "logic.py": logic, "test.py": test}, ensure_ascii=False))
    sizes[name] = (len(logic), len(test), seen)
(out / "shopagent").mkdir(exist_ok=True)
compile(agent, "shopagent", "exec")
(out / "shopagent" / "logic.py").write_text(agent, encoding="utf-8")
sizes["shopagent"] = (len(agent), 0, 0)
for k, v in sizes.items():
    print(f"{k:12} logic {v[0]:5}  test {v[1]:5}  as the agent sees it {v[2]:5}{'  OVER 6000' if v[2] > 6000 else ''}")
