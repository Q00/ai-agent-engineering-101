#!/usr/bin/env python3
"""HQ, one-off (11-25): split tools/shopagent (one 44,000-character file the branch manager could not read: read_tool
shows 12,000) into seven tools of under 12,000 characters, one per team, so that the agent can read and re-forge each.

    python split_shopagent.py <shopagent_v19 dir> <out dir>

Functions and constants are copied as they are from logic.py (by name, with ast). Only run() is cut into three steps
that pass one dict: understand (rules -> manager model), quote (prices, reservation, one signed checkout) and compose
(the reply in its fixed form). Each tool gets a small run() of its own and a test of its own.

  pricing   재경 정책 집행   floor, market price, promo, haggle, clearance, events, the shelf
  matching  세일즈 규칙      which stock a customer's words name; what a plain question is
  managers  점장 호출        점장1 / 점장2: the prompt, the call, who takes which customer
  members   리뷰·VIP·CS      sales count, regulars, VIP, customer memo, care notes
  checkout  결제서·예약      the quote lines, reservation, one signed checkout, the books
  shopdesk  게시·보고        the shop card, live numbers for the mini app, ops: shelf / status / leads
  shopagent 응대 틀          the A2A handler: loads the six, runs the three steps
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


def take(*names):
    return "\n\n".join(NODES[n] for n in names) + "\n"


HEAD = "import json, re, time, os, io, math, datetime, fcntl, httpx\n\n"
NEED = '''_M_{me} = True
globals().setdefault('TESTING', [False])               # set by shopagent.run(): a test must not leave records that look like customers


def _need(*mods):
    """Other tools this one builds on, read from tools/<name>/logic.py into this namespace (once)."""
    for m in mods:
        if '_M_' + m not in globals():
            exec(compile(open(f'tools/{{m}}/logic.py', encoding='utf-8').read(), m, 'exec'), globals())


{need}
'''


def module(me, doc, need, body, run):
    return f'"""{doc}"""\n' + HEAD + NEED.format(me=me, need=f"_need({', '.join(repr(x) for x in need)})" if need else "") + body + "\n" + run


RUN = NODES["run"]


def cut(a, b):
    i = RUN.index(a)
    j = RUN.index(b, i) if b else len(RUN)
    return RUN[i:j]


OPS = cut("    if args.get('op') == 'status'", "    settled = settled_count(kit)")
UNDERSTAND = cut("    settled = settled_count(kit)", "    # step 3: the reply in the fixed form")
QUOTE = cut("    # step 3: the reply in the fixed form", "    if missing:\n        when = ''")
COMPOSE = cut("    if missing:\n        when = ''", "    out = {'reply': reply, 'state': 'input_required'}")
PRE = RUN[:RUN.index("    if not getattr(kit, '_testing', False): write_live(lines, now)")]

files = {}
files["pricing"] = (module("pricing", "pricing (재경 정책 집행): what a unit may cost a customer. The floor (cost + 10% + fee + gas), the market price\n"
    "(3% under the same-grade median from data/prices.json), opening promo, haggle cap, clearance under 12 h of shelf\n"
    "life, payday / market day, and the shelf: the sellable stock as lines, one per SKU and grade. Numbers only; no words.\n", [],
    take("GAS_SHARE", "promo_price", "haggle_price", "exp_epoch", "ratios", "load_prices", "dyn_ref", "dyn_price", "town_event", "shelf", "for_clerk", "warranty"),
    '''def run(args, kit):
    """Ask what a unit would cost: {listed, cost, grade, sku?} -> floor and price as the shop would quote them now."""
    listed, cost, g = int(args.get('listed', 0)), int(args.get('cost', 0)), str(args.get('grade', 'B')).upper()
    if not listed or not cost or g not in ('A', 'B', 'C'): return {'ok': False, 'error': 'listed, cost, grade(A|B|C) are required'}
    now, rr = int(time.time()), ratios()
    floor = min(listed, math.ceil((cost * 1.10 + 210 + GAS_SHARE) / .99))
    ref = dyn_ref(load_prices(), str(args.get('sku', '')), g, rr, now)
    price, hold = dyn_price(listed, floor, int(listed * rr[g]), ref)
    return {'ok': True, 'floor': floor, 'market_ref': ref, 'price': price, 'held_at_floor': hold}
'''),
'''import time, math


def test(run, kit):
    g = run.__globals__
    now = int(time.time()); rr = {'A': .85, 'B': .73, 'C': .58}
    fresh = {'updated_at': now - 60, 'skus': {'s': {'A': {'min': 8000, 'median': 9000, 'n': 3}}}}
    assert g['dyn_ref'](fresh, 's', 'A', rr, now) == 9000.0                               # the median, not the minimum
    assert abs(g['dyn_ref'](fresh, 's', 'B', rr, now) - 9000 / .85 * .73) < 1e-6          # another grade, scaled
    assert g['dyn_ref'](fresh, 'zz', 'A', rr, now) is None
    assert g['dyn_ref']({'updated_at': now - 7200, 'skus': fresh['skus']}, 's', 'A', rr, now) is None   # a stale sheet is not used
    assert g['dyn_price'](10000, 3000, 8500, 8000.0) == (7760, False)                     # 3% under the reference
    assert g['dyn_price'](10000, 8000, 8500, 8000.0) == (8000, True)                      # never under the floor
    assert g['dyn_price'](10000, 3000, 8500, None) == (8500, False)
    assert g['dyn_price'](7000, 3000, 5000, 8000.0) == (7000, False)                      # never over list
    assert g['promo_price'](10000, 3000, 0) == 9000 and g['promo_price'](10000, 9500, 0) == 9500
    assert g['promo_price'](10000, 3000, 3) == 10000 and g['promo_price'](10000, 3000, 9) == 9000
    assert g['haggle_price'](10000, 3000, 5) == 9500 and g['haggle_price'](10000, 3000, 50) == 9500   # 5% cap
    assert g['haggle_price'](10000, 9800, 5) == 9800
    t = time.time()
    inv = [{'unit': 'u1', 'sku': 'egg', 'name': '계란 20구', 'list_price': 12000, 'cost': 6000, 'grade': 'B', 'expires_at': t + 86400 * 3, 'cert': 'c'},
           {'unit': 'u2', 'sku': 'fish', 'name': '가자미', 'list_price': 12000, 'cost': 6000, 'grade': 'C', 'expires_at': t + 5 * 3600, 'cert': 'c'},
           {'unit': 'u3', 'sku': 'old', 'name': '지난 것', 'list_price': 9000, 'cost': 4000, 'grade': 'C', 'expires_at': t - 10, 'cert': 'c'}]
    lines = g['shelf'](inv, {'u9'}, int(t))
    by = {ln['sku']: ln for ln in lines}
    assert set(by) == {'egg', 'fish'}                                                     # expired stock is not on the shelf
    assert by['egg']['units'][0]['price'] >= math.ceil((6000 * 1.10 + 210 + 103) / .99)   # floor: cost + 10% + fee + gas
    assert by['fish']['units'][0]['clear'] and by['fish']['units'][0]['price'] == 3000    # under 6 h: clearance at half of cost
    assert g['warranty']({'hours': 100}) == 24 and g['warranty']({'hours': 5}) == 5
    r = run({'listed': 10000, 'cost': 5000, 'grade': 'B'}, kit)
    assert r['ok'] and r['floor'] <= r['price'] <= 10000
''')

files["matching"] = (module("matching", "matching (세일즈 규칙): which stock a customer's words name, and what counts as a plain question that code may\n"
    "answer at once. Anything else (a budget, a period of use, several items, haggling, a follow-up) goes to a manager.\n", [],
    take("MULTI", "STOP", "SYN", "NOISE", "TO_MODEL", "keywords", "match_lines", "ROUTINE", "routine", "rule_pick"),
    '''def run(args, kit):
    """{text} -> what is left once routine phrases are taken out, and whether a manager would be called for it."""
    text = str(args.get('text', ''))
    rest = routine(text)
    to_model = bool(len(rest) > 45 or any(w in rest for w in TO_MODEL) or MULTI.search(rest))
    return {'ok': True, 'rest': rest, 'goes_to_manager': to_model}
'''),
'''def test(run, kit):
    g = run.__globals__
    water = [{'id': 'i1', 'sku': 'w', 'name': '몽베스트 생수 2L', 'grade': 'A', 'units': [{'hours': 500, 'price': 3000}]}]
    assert g['match_lines']('취나물 얼마예요?', water) == {}                                 # 물 in 취나물 is not 생수
    assert g['match_lines']('물 있어요?', water)
    fish = [{'id': 'i1', 'sku': 'f', 'name': '손질 가자미 1팩 (400g 내외)', 'grade': 'B', 'units': [{'hours': 10, 'price': 7000}]}]
    assert g['match_lines']('명란젓 400g 미만 포장', fish) == {}                             # a size alone is not a product
    assert g['match_lines']('생선 있어요?', fish)                                            # 생선 -> 가자미
    egg = [{'id': 'i1', 'sku': 'e', 'name': '한계란 유정란 20구', 'grade': 'B', 'units': [{'hours': 60, 'price': 8000}]},
           {'id': 'i2', 'sku': 'e', 'name': '한계란 유정란 20구', 'grade': 'C', 'units': [{'hours': 20, 'price': 6000}]}]
    assert [ln['grade'] for ln in g['rule_pick']('계란 있어요?', egg, None)] == ['B']         # A/B before C
    assert g['rule_pick']('계란 있어요?', egg, [{'them': '아까'}]) is None                    # a follow-up: a manager reads it
    assert g['rule_pick']('계란 중 C등급은 제외하고 소량 포장으로 알려주세요', egg, None) is None
    assert g['rule_pick']('귀리 있나요?', [], None) is None
    long_ = '안녕하세요. 포럼에 올리신 계란 재고가 지금도 있나요? 실제 등급, 소비기한, 현재 가격을 확인해 주시고 서명된 checkout_jwt도 보내주세요.'
    assert g['rule_pick'](long_, egg, None)                                                 # routine phrases do not force a manager
    assert run({'text': '오늘 저녁 반찬 추천해 주세요'}, kit)['goes_to_manager'] is True
''')

files["managers"] = (module("managers", "managers (점장 호출): the two manager models that read what a customer wrote. 점장1 (Codex, port 9001) and 점장2\n"
    "(Claude, port 9002) each own product families (hq/managers.json, the owner's); a busy manager is skipped. A manager\n"
    "only chooses from the stock list and gives a sentence of advice; code writes every number.\n", [],
    take("CLERKS", "managers", "SYSTEM", "parse_json", "clerk_order", "ask_clerk"),
    '''def run(args, kit):
    """Who takes which customer now: the assignment, and for {text} the order in which managers would be tried."""
    ms = managers()
    return {'ok': True, 'managers': [{'name': n, 'port': p, 'families': list(f)} for p, n, f in ms],
            'order_for_text': [n for _, n, _ in clerk_order(str(args.get('text', '')))]}
'''),
'''def test(run, kit):
    g = run.__globals__
    assert g['parse_json']('말 {"a": 1} 끝') == {'a': 1} and g['parse_json']('없음') is None
    assert g['parse_json']('```json\\n{"intent": "buy", "pick": ["i1"]}\\n```')['pick'] == ['i1']
    r = run({'text': '고등어 있어요?'}, kit)
    assert r['ok'] and len(r['managers']) >= 2
    owner = [m['name'] for m in r['managers'] if '고등어' in m['families']]
    assert not owner or r['order_for_text'][0] == owner[0]                                  # the family's owner is tried first
    assert '{who}' in g['SYSTEM'] and 'JSON' in g['SYSTEM']
''')

files["members"] = (module("members", "members (리뷰·VIP·CS의 기억): what the shop knows about a customer. Sales counted from the public ledger (every URL\n"
    "this shop has had), regulars' discount, VIP mark, the memo a manager sees, and care notes: what we promised or got\n"
    "wrong for this customer, said first when they come.\n", ["matching"],
    take("is_ours", "settled_count", "SPEC", "spec_gap", "care_add", "care_for", "care_lines", "vip_of", "customer_memo", "regular_pct"),
    '''def run(args, kit):
    """{customer} -> what we remember: purchases, regular discount, VIP mark, memo, open care notes."""
    who = str(args.get('customer', '')).strip()
    if not who: return {'ok': False, 'error': 'customer is required'}
    pct, n = regular_pct(who)
    notes, _ = care_for(who, int(time.time()))
    return {'ok': True, 'purchases': n, 'regular_discount_pct': pct, 'vip': vip_of(who), 'memo': customer_memo(who),
            'care_notes': [{k: x.get(k) for k in ('kind', 'wanted', 'item', 'spec_gap')} for x in notes]}
'''),
'''def test(run, kit):
    g = run.__globals__
    assert g['is_ours']({'shop': 'https://x.example/'}, '아마-ZONE', 'https://x.example')
    assert g['is_ours']({'shop': '아마-ZONE'}, '아마-ZONE', None) and not g['is_ours']({'shop': 'https://y'}, '아마-ZONE', 'https://x')
    assert g['is_ours']({'shop': 'https://old.example'}, '아마-ZONE', ['https://new.example', 'https://old.example/'])   # an earlier tunnel URL
    assert g['spec_gap']('우포 계란 60구는 재고가 없고', '한계란 유정란 20구') == '60구 / 20구'
    assert g['spec_gap']('계란 20구를 찾았는데', '한계란 유정란 20구') is None
    L = [{'id': 'i1', 'sku': 'egg', 'name': '한계란 유정란 20구', 'grade': 'B', 'units': [{'hours': 50, 'price': 8000}]}]
    c = g['care_lines']('이태식-c58c', [{'kind': 'lead', 'wanted': '계란', 'item': '한계란 유정란 20구', 'sku': 'egg', 'spec_gap': '60구 / 20구'}], L, None)
    assert '이태식님' in c[0] and '규격과 다릅니다' in c[0]                                    # we told them on the forum: say what differs
    c = g['care_lines']('이태식-c58c', [{'kind': 'lead', 'wanted': '계란', 'item': '한계란 유정란 20구', 'sku': 'egg'}], [], None)
    assert '다른 분께 팔렸습니다' in c[0] and '죄송' in c[0]                                   # it sold out since: say so and apologise
    assert '고쳤습니다' in g['care_lines']('김은선-6a20', [{'kind': 'payment_failed'}], [], None)[0]
    c = g['care_lines']('경병권-eb34', [{'kind': 'missing', 'wanted': ['계란']}], L, None)
    assert '지금은 있습니다' in c[0]                                                          # what they could not find is in now
    assert g['regular_pct']('처음 온 손님-zz')[0] == 0 and g['vip_of']('한 번도 안 온 손님-zz') is None
    assert g['customer_memo']('한 번도 안 온 손님-zz') == ''                                  # nothing on file: nothing invented
    r = run({'customer': '처음 온 손님-zz'}, kit)
    assert r['ok'] and r['purchases'] == 0 and r['care_notes'] == []
''')

quote_fn = '''def quote(c):
    """Step 2 of an answer. For each pick: the price (promo, haggle, regular, event), a 5-minute reservation and the books;
    one signed checkout for the first pick. c is the answer's dict; sets c['options'], c['body'], c['any_event']."""
    picks, lines, kit, args, now, dry = c['picks'], c['lines'], c['kit'], c['args'], c['now'], c['dry']
    promo, settled, nth, pct, rpct, epct, ename = c['promo'], c['settled'], c['nth'], c['pct'], c['rpct'], c['epct'], c['ename']
''' + QUOTE.replace("    # step 3: the reply in the fixed form\n", "") + "    c['options'], c['body'], c['any_event'] = options, body, any_event\n"
files["checkout"] = (module("checkout", "checkout (결제서·예약): turns picks into quotes. The line a customer reads (name, certified grade, shelf life, price),\n"
    "the 5-minute reservation and the append-only books, and the signed checkout: one an answer, short, so that a\n"
    "customer's kit pays it by the shop's name alone.\n", ["pricing"],
    take("line_text") + "\n" + quote_fn,
    '''def run(args, kit):
    """{name, grade, hours, price} -> the quote line exactly as a customer would read it."""
    try: return {'ok': True, 'line': line_text(str(args['name']), str(args['grade']), args.get('hours'), int(args['price']))}
    except (KeyError, ValueError, TypeError): return {'ok': False, 'error': 'name, grade, price are required'}
'''),
'''import time


def test(run, kit):
    g = run.__globals__
    line = g['line_text']('한계란 유정란 20구', 'B', 60, 8429)
    for must in ('한계란 유정란 20구', '시장 인증 B등급', '남은 기한 60시간', '8,429크레딧', '결제서'):   # the things a customer needs to buy
        assert must in line, must
    assert run({'name': '귀리', 'grade': 'A', 'hours': 500, 'price': 8840}, kit)['line'].startswith('귀리')
    now = int(time.time())
    u = lambda i, price: {'unit': f'test-{i}-{now}', 'price': price, 'floor': 3000, 'hours': 60, 'hold': False, 'ref': None, 'cert': 'c'}
    ln1 = {'id': 'i1', 'sku': 'egg', 'name': '한계란 유정란 20구', 'grade': 'B', 'units': [u(1, 8000)]}
    ln2 = {'id': 'i2', 'sku': 'kim', 'name': '총각김치 2kg', 'grade': 'A', 'units': [u(2, 10000)]}
    c = {'picks': [(ln1, ln1['units'][0]), (ln2, ln2['units'][0])], 'lines': [ln1, ln2], 'kit': kit, 'args': {'claimed_from': '운영자-점검'},
         'now': now, 'dry': True, 'promo': False, 'settled': 3, 'nth': 4, 'pct': 5, 'rpct': 0, 'epct': 3, 'ename': '장날'}
    g['quote'](c)                                                                          # dry: nothing is reserved, booked or signed
    o = c['options']
    assert o[0]['checkout_jwt'] == 'DRY-RUN' and o[1]['checkout_jwt'] is None              # one checkout an answer
    assert o[0]['price'] == int(int(8000 * .95) * .97) and type(o[0]['price']) is int      # haggle 5%, then market day 3%
    assert 'cert' not in o[0] and o[0]['warranty_hours'] == 24
    assert '결제서 드립니다' in c['body'][0] and '5분간 잡아 두었습니다' in c['body'][1] and c['any_event']
''')

ops_fn = '''def desk_op(args, kit, lines, now):
    """The branch manager's and the owner's ops on the shop tool: status, leads, shelf. None when args name no op."""
''' + OPS + "    return None\n"
files["shopdesk"] = (module("shopdesk", "shopdesk (게시·보고): what the shop shows outside a sale. The card's text, the live numbers of the mini app\n"
    "(app/live.json), and three ops the branch manager and the owner call through shopagent: shelf (real stock for a forum\n"
    "post), status (sales from the ledger), leads (customers who wrote that they could not find something we have).\n", ["pricing", "matching", "members", "checkout"],
    take("DESC", "write_card", "write_live") + "\n" + ops_fn,
    '''def run(args, kit):
    """The ops need the shop's stock and are served by shopagent: shopagent {"op": "shelf" | "status" | "leads"}."""
    return {'ok': True, 'use': 'shopagent {"op": "shelf" | "status" | "leads"}', 'card_text': DESC}
'''),
'''import time


def test(run, kit):
    g = run.__globals__
    assert '집밥 재료 전문' in g['DESC'] and '② 다른 가게의 최근 거래가' in g['DESC'] and '⑥ 오픈 기념 특가 찬스' in g['DESC']
    now = int(time.time())
    lines = [{'id': 'i1', 'sku': 'oat', 'name': '특 귀리', 'grade': 'A', 'units': [{'unit': 'u1', 'price': 2000, 'floor': 1500, 'hours': 500, 'hold': False, 'ref': None, 'cert': 'c'}]}]
    assert g['desk_op']({'text': '귀리 있어요?'}, kit, lines, now) is None                   # not an op: the answer goes on
    sh = g['desk_op']({'op': 'shelf'}, kit, lines, now)
    assert sh['shelf'][0]['name'] == '특 귀리' and sh['shelf'][0]['grade'] == 'A' and 'data' not in sh
    assert isinstance(g['desk_op']({'op': 'leads'}, kit, lines, now)['leads'], list)
    assert run({}, kit)['ok']
''')

understand_fn = '''def understand(c):
    """Step 1 of an answer: what does the customer want? Rules pick a plain question; otherwise a manager model reads the
    message; if no manager answers, the shelf is searched by code. Returns {'defer': True} for a complaint, else None,
    and fills c: d, who, step, picks, missing, vip, discounts (pct, rpct, epct), care lines."""
    t, now, args, kit, lines, log, dry, haggled, next_open = c['t'], c['now'], c['args'], c['kit'], c['lines'], c['log'], c['dry'], c['haggled'], c['next_open']
''' + UNDERSTAND + "    c.update(d=d, who=who, step=step, picks=picks, missing=missing, vip=vip, settled=settled, nth=nth, promo=promo, pct=pct,\n" \
    "             rpct=rpct, bought=bought, epct=epct, ename=ename, cnotes=cnotes, cseen=cseen, clines=clines)\n    return None\n"
compose_fn = '''def compose(c):
    """Step 3 of an answer: the reply in its fixed form. What we owe this customer first, then the quote lines, what we do
    not have, the manager's sentence of advice, and how to pay."""
    t, now, args, lines, dry, next_open = c['t'], c['now'], c['args'], c['lines'], c['dry'], c['next_open']
    d, missing, options, body, any_event, vip = c['d'], c['missing'], c['options'], c['body'], c['any_event'], c['vip']
    nth, rpct, bought, epct, ename, clines, cnotes, cseen = c['nth'], c['rpct'], c['bought'], c['epct'], c['ename'], c['clines'], c['cnotes'], c['cseen']
''' + COMPOSE + "    c['body'] = body\n    return reply\n"
pre = PRE + "    if not getattr(kit, '_testing', False): write_live(lines, now)   # the mini app's numbers\n"
tail = '''    op = desk_op(args, kit, lines, now)
    if op is not None: return op
    c = {'t': t, 'now': now, 'args': args, 'kit': kit, 'lines': lines, 'log': log, 'dry': dry, 'haggled': haggled, 'next_open': next_open}
    if understand(c): return {'defer': True}
    quote(c)
    reply = compose(c)
    options, missing = c['options'], c['missing']
    # A quote closes the task: on an open task the kit keeps earlier artifacts and a customer's kit pays the FIRST checkout
    # it finds (11-25: two customers paid an already sold checkout again). A reply without a checkout stays open.
    out = {'reply': reply, 'state': 'completed' if options else 'input_required'}
    if options: out['data'] = options[0]                 # the one checkout; the customer's kit pays it by the shop's name alone
    if dry: log['from'] = '운영자-점검'
    visit({**log, 'step': c['step'], 'clerk': c['who'], 'intent': c['d'].get('intent'), 'result': 'quoted' if options else ('missing' if missing else 'talked'),
           'picks': [(o['name'][:20], o['claim'], o['price']) for o in options], 'missing': missing, 'reply': reply[:600]})
    if not getattr(kit, '_testing', False): write_live(lines, now)   # a test must not overwrite the app's numbers
    return out
'''
agent_doc = ("shopagent (응대 틀): the shop's A2A handler. An answer is three steps over one dict: understand (rules pick a plain\n"
    "question, else a manager model reads it, else the shelf is searched), quote (prices, reservation, one signed checkout),\n"
    "compose (the reply in its fixed form). The work is in six tools this one loads, each under 12,000 characters so the\n"
    "branch manager can read and re-forge it: pricing, matching, managers, members, checkout, shopdesk.\n"
    "v1-v18 by the agent, v19-v43 one HQ file (44,000 characters), split by HQ on 11-25 so later changes are the agent's.\n")
files["shopagent"] = (f'"""{agent_doc}"""\n' + HEAD + NEED.format(me="shopagent", need="_need('pricing', 'matching', 'managers', 'members', 'checkout', 'shopdesk')")
    + take("visit") + "\n" + understand_fn + "\n\n" + compose_fn + "\n\n" + pre + tail, None)

DESCS = {
 "pricing": "재경 정책 집행. 하한(원가×1.10+수수료+가스비), 시세(같은 등급 중앙값 −3%), 오픈 프로모션, 흥정 5% 상한, 기한 12시간 미만 떨이, 월급날·장날, 진열 재고(shelf). args: listed, cost, grade, sku → 지금 매길 하한과 가격",
 "matching": "세일즈 규칙. 손님 말이 어느 재고를 가리키는지(상품명 단어 맞추기), 코드가 바로 답해도 되는 단순 문의인지. args: text → 의례적 문구를 뺀 나머지와 점장 호출 여부",
 "managers": "점장 호출. 점장1(Codex 9001)·점장2(Claude 9002)의 지침, 호출, 품목군 배정(hq/managers.json). args: text → 배정과 호출 순서",
 "members": "리뷰·VIP·CS의 기억. 원장에서 센 판매 수, 단골 할인, VIP, 손님 메모, 케어 메모(약속·불편). args: customer → 그 손님에 대해 기억하는 것",
 "checkout": "결제서·예약. 견적 줄(상품명·시장 인증 등급·남은 기한·가격), 5분 예약과 장부, 서명한 결제서(답장당 하나). args: name, grade, hours, price → 손님이 읽는 견적 줄",
 "shopdesk": "게시·보고. 가게 카드 문구, 미니앱 실시간 숫자, shelf·status·leads(이 셋은 shopagent {\"op\":...}로 부른다). args: 없음",
}
PERMS = {
 "pricing": "  network: [market.ourolabs.ai]\n  write: [data/village_cache.json]\n  timeout: 20\n",
 "matching": "  timeout: 10\n",
 "managers": "  network: [127.0.0.1]\n  write: [data/clerk-9001.lock, data/clerk-9002.lock]\n  timeout: 60\n",
 "members": "  network: [market.ourolabs.ai]\n  write: [data/settle_state.json, data/care.json, data/care_seen.json]\n  timeout: 30\n",
 "checkout": "  write: [data/book.jsonl]\n  identity: [shop]\n  wallet: [sign_jwt]\n  pay_limit: 0\n  timeout: 20\n",
 "shopdesk": "  network: [market.ourolabs.ai]\n  write: [card.json, app/live.json, data/leads_done.json, data/settle_state.json, data/care.json, data/village_cache.json]\n  timeout: 20\n",
}
for name, (logic, test) in files.items():
    d = out / name
    d.mkdir(parents=True, exist_ok=True)
    (d / "logic.py").write_text(logic, encoding="utf-8")
    compile(logic, name, "exec")
    if name == "shopagent":
        continue
    (d / "test.py").write_text(test, encoding="utf-8")
    compile(test, name + "_test", "exec")
    (d / "permission.yml").write_text(f"name: {name}\ndescription: {DESCS[name]}\npermission:\n{PERMS[name]}logic: logic.py\ntest: test.py\nversion: 1\n", encoding="utf-8")
print({n: len(v[0]) for n, v in files.items()})
