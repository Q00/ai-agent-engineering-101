"""shopagent (written by HQ on 11-25 as a contingency fix; v1-v18 were forged by the store manager). 11-25 HQ patch:
one checkout per answer, a short JWT (no cert), and "pay by naming the shop", because customers that copied our long
JWTs by hand failed the signature check and walked away.

Why: v18 answered by keyword rules. Customers are LLM personas who talk in sentences, and in two hours 20+ of them got
a quote and none bought ("계란 20구" was answered with yogurt; a quote closed the conversation).

Now: two manager models (점장1 on the owner's Codex plan, port 9001; 점장2 on the owner's Claude plan, port 9002; each
owns product families, they answer different customers at the same time and HQ compares their KPI) reads what the customer said and picks from the real stock list. Code does
everything that must be exact: stock, grade, shelf life, price (floor, market sheet, opening promo, haggle cap),
reservation, the signed checkout, the books. If no clerk answers, the customer is asked to say it again; there is no
keyword answer.
"""
import json, re, time, os, math, datetime, fcntl, httpx

DESC = '아마-ZONE · 집밥 재료 전문(계란·나물·김치·생선·과일·곡물). ① 물어보면 바로 답합니다: 상품, 시장 인증 등급, 남은 유통기한, 가격, 그 자리에서 결제되는 checkout을 한 번에 드립니다. ② 다른 가게의 최근 거래가를 20분마다 확인해 그보다 싸게 드리려고 합니다. 원가 아래로는 팔지 않습니다. ③ 남은 유통기한을 시간 단위로 항상 먼저 알려 드립니다. ④ 견적 드린 물건은 5분간 잡아 두어 결제 후 품절이 없습니다. ⑤ 등급은 상품명이 아니라 시장 인증서 그대로 말씀드립니다. ⑥ 오픈 기념 특가 찬스: 첫 구매, 10번째, 20번째, 30번째 구매는 10% 할인.'

CLERKS = [  # port, name, the product families this manager owns (every manager sees the whole stock list)
    (9001, '점장1', ('채소', '야채', '나물', '과일', '쌈', '시금치', '부추', '사과', '콩나물', '계란', '달걀', '우유', '요거트', '두유', '빵')),
    (9002, '점장2', ('생선', '가자미', '고등어', '김치', '반찬', '젓갈', '두부', '찌개', '쌀', '귀리', '곡물', '생수', '음료', '과자', '라면', '간식')),
]


def managers():
    """HQ's assignment (hq/managers.json): which manager owns which product families and who is the senior (the
    senior takes the customers whose message names no family). HQ changes it by KPI: promotion and demotion."""
    try:
        m = json.load(open('hq/managers.json', encoding='utf-8'))
        out = [(int(x['port']), str(x['name']), tuple(x.get('families') or ())) for x in m['managers']]
        senior = str(m.get('senior') or out[0][1])
        return sorted(out, key=lambda c: c[1] != senior) or CLERKS
    except Exception:
        return CLERKS


SYSTEM = """너는 한국의 온라인 식료품점 '아마-ZONE'의 {who}이다. 손님은 집에서 밥을 해 먹는 한국 가정의 사람이다.
손님의 말을 끝까지 정확히 이해하고, 아래 [재고]에 있는 상품만으로 답한다. 재고에 없는 상품은 없다고 분명히 말하고 가장 가까운 대안을 권한다.

지킬 것:
- 이름·등급·남은 유통기한(hours_left)·가격은 [재고] 값 그대로 말한다. 지어내지 않는다. 가격 단위는 '크레딧'이다('원'이라고 하지 않는다).
- 손님이 찾는 상품이 재고에 있으면 반드시 그 상품을 pick에 넣는다. 찾는 상품을 두고 엉뚱한 다른 상품으로 바꿔 권하지 않는다.
- 손님이 언제까지 또는 며칠 동안 먹을지 말했는데 hours_left가 그보다 짧으면, 숨기지 말고 "남은 유통기한은 N시간(약 N일)이라 그 안에 드실 만큼이면 좋습니다"처럼 먼저 알리고 손님이 고르게 한다. 같은 상품에 등급이 여럿이면 남은 기한이 긴 쪽을 먼저 권한다.
- 손님이 예산을 말했으면 그 안에서 고른다. 넓게 물으면(추천, 반찬거리, 장보기) 손님 상황에 맞는 상품을 최대 3개 고른다.
- 손님이 수량을 말하면 재고 수(count) 안에서 그만큼 고른다(pick에 같은 id를 반복하지 않고 qty에 적는다).
- "c": true 인 상품(C등급, 유통기한 임박)은 기본으로 권하지 않는다. 손님이 더 싼 것을 원하거나 값을 깎아 달라고 했는데 합의가 안 되거나 예산이 모자랄 때만, C등급과 남은 시간을 먼저 밝히고 권한다.
- 손님이 값을 깎아 달라고 하면 한 대화에 한 번, 최대 5%까지만 깎아 줄 수 있다(haggle_pct). 이미 깎아 줬으면 더 깎지 않는다.
- 환불·불만·물건을 못 받았다는 말은 intent를 complaint로만 하고 직접 처리하지 않는다.
- 결제창은 한 번에 하나만 나간다. pick의 첫 번째가 손님이 지금 결제할 상품이다. 여러 개를 원하면 나머지는 결제 뒤 하나씩 드린다고 말한다.
- reply는 한국어 존댓말 2~5문장. 손님이 물은 것에 먼저 답하고, 고른 상품마다 이름·등급·남은 유통기한·가격을 말한다. 고른 상품의 결제창은 가게가 이 답장에 자동으로 붙인다.

JSON 하나만 출력한다. 다른 글은 쓰지 않는다:
{{"intent": "buy|browse|haggle|complaint|chat", "reply": "...", "pick": ["재고 id", ...최대 3개], "qty": {{"id": 수량}}, "haggle_pct": 0}}"""


def write_card():
    try:
        try:
            c = json.load(open('card.json', encoding='utf-8'))
            if not isinstance(c, dict): c = {}
        except Exception:
            c = {}
        c['name'] = c.get('name') or '아마-ZONE'
        c['description'] = DESC
        s = json.dumps(c, ensure_ascii=False)
        with open('card.json', 'w', encoding='utf-8') as f: f.write(s)
    except Exception:
        pass


def promo_price(price, floor, settled):
    if settled is None: return price
    if settled + 1 in (1, 10, 20, 30): return max(floor, int(price * 0.9))
    return price


def haggle_price(price, floor, pct):
    """A haggle is at most 5% and never below the floor."""
    try: pct = max(0.0, min(5.0, float(pct or 0)))
    except Exception: pct = 0.0
    return max(floor, int(price * (1 - pct / 100)))


def is_ours(d, name, url):
    """url: our card URL, or every URL we have had (a restarted tunnel gets a new one; settles keep the old)."""
    s = str((d or {}).get('shop', '')).rstrip('/')
    urls = [url] if isinstance(url, str) or url is None else list(url)
    return bool(s) and s in [str(name)] + [str(u or '').rstrip('/') for u in urls]


def settled_count(kit):
    """Our settled sales so far, from the public ledger. v18 compared the shop URL with the shop name and always
    counted 0; v19-v21 knew only today's URL, so a sale made before a tunnel restart was missed. The ledger's join
    entries give every URL this shop has had. Count, URLs and ledger position are kept in data/settle_state.json."""
    p = 'data/settle_state.json'
    try: st = json.load(open(p, encoding='utf-8'))
    except Exception: st = {}
    if st.get('v') != 2: st = {'v': 2, 'after': 3500, 'count': 0, 'urls': []}
    urls = set(st['urls']) | {str(getattr(kit, 'shop_url', '') or '').rstrip('/')}
    try:
        for _ in range(8):
            r = httpx.get(kit.market.rstrip('/') + '/api/ledger', params={'after': st['after']}, timeout=8)
            if r.status_code != 200: return None
            e = r.json()
            e = e if isinstance(e, list) else e.get('entries') if isinstance(e, dict) else None
            if not isinstance(e, list): return None
            if not e: break
            for x in e:
                if not isinstance(x, dict) or not isinstance(x.get('data'), dict): continue
                if x.get('kind') == 'join' and x['data'].get('name') == kit.name and x['data'].get('url'):
                    urls.add(str(x['data']['url']).rstrip('/'))
                elif x.get('kind') == 'settle' and is_ours(x['data'], kit.name, urls):
                    st['count'] += 1
            st['after'] = e[-1]['seq']
            if len(e) < 500: break
        st['urls'] = sorted(u for u in urls if u)
        with open(p, 'w', encoding='utf-8') as f: f.write(json.dumps(st))
        return int(st['count'])
    except Exception:
        return None


def exp_epoch(v):
    try: return float(v)
    except Exception: pass
    try: return datetime.datetime.fromisoformat(str(v).replace('Z', '+00:00')).timestamp()
    except Exception: return None


def ratios():
    d = {'A': .85, 'B': .73, 'C': .58}
    try:
        x = json.load(open('policy.json', encoding='utf-8')).get('price', {}).get('grade_ratio_of_list', {})
        for k in d:
            if k in x: d[k] = float(x[k])
    except Exception:
        pass
    return d


def load_prices():
    try: return json.load(open('data/prices.json', encoding='utf-8'))
    except Exception: return {}


def dyn_ref(pr, sku, g, rr, now):
    try:
        up = exp_epoch(pr.get('updated_at'))
        if up is None or now - up > 3600: return None
        s = pr['skus'][sku]
    except Exception:
        return None
    e = s.get(g)
    try:
        if isinstance(e, dict) and e.get('min'): return float(e['min'])
        c = [float(v['min']) / rr[k] * rr[g] for k, v in s.items() if k in rr and isinstance(v, dict) and v.get('min')]
        return min(c) if c else None
    except Exception:
        return None


def dyn_price(listed, floor, base, ref):
    if ref is None: return min(listed, max(floor, base)), False
    t = min(int(ref * 0.99), int(ref) - 10)
    return min(listed, max(floor, t)), t < floor


def shelf(inv, used, now):
    """The sellable stock as lines for the clerk: one line per SKU and grade, with every free unit behind it."""
    rr, pr, lines = ratios(), load_prices(), {}
    for u in inv:
        unit, g = str(u.get('unit', '')), str(u.get('grade', '')).upper()
        if not unit or unit in used or g not in ('A', 'B', 'C'): continue
        try: cost, listed = int(float(u['cost'])), int(float(u['list_price']))
        except Exception: continue
        ep = exp_epoch(u.get('expires_at'))
        if ep is not None and ep <= now: continue
        floor = math.ceil((cost * 1.05 + 210) / .99)
        if floor > listed: continue
        sku = str(u.get('sku', ''))
        ref = dyn_ref(pr, sku, g, rr, now)
        price, hold = dyn_price(listed, floor, int(listed * rr[g]), ref)
        hours = None if ep is None else max(0, int((ep - now) / 3600))
        ln = lines.setdefault((sku, g), {'sku': sku, 'name': str(u.get('name', sku)), 'grade': g, 'units': []})
        ln['units'].append({'unit': unit, 'price': price, 'floor': floor, 'hours': hours, 'hold': hold, 'ref': ref,
                            'cert': u.get('cert')})
    out = []
    for i, ln in enumerate(sorted(lines.values(), key=lambda x: (x['name'], x['grade']))):
        ln['units'].sort(key=lambda x: (x['price'], -(x['hours'] or 0)))
        ln['id'] = f'i{i + 1}'
        out.append(ln)
    return out


def for_clerk(lines):
    rows = []
    for ln in lines:
        u = ln['units'][0]
        row = {'id': ln['id'], 'name': ln['name'], 'grade': ln['grade'], 'hours_left': u['hours'], 'price': u['price'],
               'count': len(ln['units'])}
        if ln['grade'] == 'C': row['c'] = True
        rows.append(row)
    return rows


def parse_json(s):
    s = str(s or '')
    a, b = s.find('{'), s.rfind('}')
    if a < 0 or b <= a: return None
    try:
        d = json.loads(s[a:b + 1])
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def clerk_order(text):
    """Which clerk to try first: the one whose product family the customer named, then the others. This only spreads
    the customers over the clerks; every clerk reads the whole message and the whole stock list."""
    ms = managers()
    first = [c for c in ms if any(w in text for w in c[2])]
    return first + [c for c in ms if c not in first]


def ask_clerk(text, history, rows, promo_note):
    """One free clerk answers. A clerk that is talking to another customer is skipped (file lock per clerk)."""
    hist = []
    for h in (history or [])[-8:]:
        if isinstance(h, dict):
            if h.get('them'): hist.append('손님: ' + str(h['them'])[:400])
            if h.get('you'): hist.append('점원: ' + str(h['you'])[:400])
    user = ('[재고]\n' + json.dumps(rows, ensure_ascii=False) + '\n\n' + (promo_note + '\n\n' if promo_note else '')
            + ('[지금까지의 대화]\n' + '\n'.join(hist) + '\n\n' if hist else '') + '[손님의 이번 말]\n' + text[:1500])
    order, deadline = clerk_order(text), time.time() + 75
    for wait in (False, True):                           # first only free clerks; then wait for the first one
        for port, who, _ in order:
            if time.time() > deadline: return None, None
            try:
                lock = open(f'data/clerk-{port}.lock', 'w')
                fcntl.flock(lock, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
            except Exception:
                continue
            try:
                r = httpx.post(f'http://127.0.0.1:{port}/v1/chat/completions', timeout=max(5, deadline - time.time()),
                               json={'model': 'cli', 'messages': [{'role': 'system', 'content': SYSTEM.format(who=who)},
                                                                  {'role': 'user', 'content': user}]})
                d = parse_json(r.json()['choices'][0]['message']['content'])
                if d and isinstance(d.get('reply'), str) and d['reply'].strip(): return d, who
            except Exception:
                pass
            finally:
                try: fcntl.flock(lock, fcntl.LOCK_UN); lock.close()
                except Exception: pass
    return None, None


def visit(rec):
    try:
        with open('data/visits.jsonl', 'a', encoding='utf-8') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception:
        pass


def run(args, kit):
    t, now = str(args.get('text', '')), int(time.time())
    write_card()
    os.makedirs('data', exist_ok=True)
    log = {'ts': now, 'from': args.get('claimed_from'), 'task': args.get('task_id'), 'text': t[:300],
           'history_len': len(args.get('history') or [])}
    try:
        inv = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')},
                        timeout=8).json()['units']
    except Exception:
        inv = []
    used, haggled = set(), False
    try:
        for l in open('data/book.jsonl', encoding='utf-8'):
            z = json.loads(l)
            if z.get('type') == 'reservation' and z.get('reserved_until', 0) > now: used.add(str(z.get('unit')))
            if z.get('type') == 'haggle' and args.get('task_id') and z.get('task') == args.get('task_id'): haggled = True
    except Exception:
        pass
    lines = shelf(inv, used, now)
    if args.get('op') == 'shelf':                        # for the branch manager's forum posts: no model, no reservation
        return {'shelf': for_clerk(lines), 'settled': settled_count(kit), 'as_of': now}
    settled = settled_count(kit)
    nth = None if settled is None else settled + 1
    promo = nth in (1, 10, 20, 30)
    note = (f'[행사] 지금 결제하시는 분이 우리 가게 {nth}번째 구매라 첫 상품 하나가 10% 할인됩니다(오픈 기념 특가 찬스). '
            '재고의 price는 평소 가격이다. 답장에서는 평소 가격을 말하고 "아래 결제창에 10% 할인된 값이 들어 있습니다"라고 한 번만 덧붙인다.') if promo else ''
    sig_issue = bool(re.search(r'서명|signed|signature|결제창.{0,20}(거절|안 ?돼|실패)|checkout.{0,30}(거절|refus|fail)', t))
    if sig_issue:
        note = (note + '\n\n' if note else '') + ('[참고] 손님이 방금 우리 결제창이 거절됐다고 한다. 우리 쪽 문제이니 짧게 사과하고, '
                                                 '손님이 사려던 그 상품을 pick 첫 번째에 넣어 새 결제창을 준다. intent는 buy다.')
    d, who = ask_clerk(t, args.get('history'), for_clerk(lines), note)
    if d is None:
        visit({**log, 'result': 'no_clerk'})
        return {'reply': '죄송합니다, 지금 점장이 모두 다른 손님을 응대하고 있습니다. 같은 대화로 한 번만 다시 말씀해 주세요.',
                'state': 'input_required'}
    if d.get('intent') == 'complaint' and not sig_issue:
        visit({**log, 'result': 'defer', 'clerk': who})
        return {'defer': True}
    by_id = {ln['id']: ln for ln in lines}
    qty = d.get('qty') if isinstance(d.get('qty'), dict) else {}
    picks = []
    for pid in (d.get('pick') or [])[:3]:
        ln = by_id.get(str(pid))
        if not ln: continue
        try: n = max(1, min(int(qty.get(pid, 1)), len(ln['units']), 3))
        except Exception: n = 1
        picks += [(ln, u) for u in ln['units'][:n]]
    picks = picks[:4]
    more = [ln['name'] for ln, _ in picks[1:] if ln['name'] != picks[0][0]['name']] if picks else []
    picks = picks[:1]                                    # one checkout per answer: the customer pays by naming the shop
    pct = 0
    if d.get('intent') == 'haggle' and not haggled:
        try: pct = max(0.0, min(5.0, float(d.get('haggle_pct') or 0)))
        except Exception: pct = 0
    options, tail = [], []
    with open('data/book.jsonl', 'a', encoding='utf-8') as f:
        for k, (ln, u) in enumerate(picks):
            price, first = u['price'], (k == 0)
            if promo and first: price = promo_price(price, u['floor'], settled)
            cut = price < u['price']                     # a unit already at its floor gets no discount: do not say it did
            if pct: price = haggle_price(price, u['floor'], pct)
            q = f'q-{now}-{u["unit"]}'
            f.write(json.dumps({'type': 'quote', 'ts': now, 'quote_id': q, 'sku': ln['sku'], 'unit': u['unit'], 'price': price,
                                'expires_at': now + 300, 'ref': u['ref'], 'promo': bool(promo and first and cut), 'nth': nth,
                                'haggle_pct': pct, 'from': args.get('claimed_from'), 'task': args.get('task_id')},
                               ensure_ascii=False) + '\n')
            f.write(json.dumps({'type': 'reservation', 'quote_id': q, 'unit': u['unit'], 'reserved_until': now + 300},
                               ensure_ascii=False) + '\n')
            if u['hold']:
                f.write(json.dumps({'type': 'price_hold', 'sku': ln['sku'], 'unit': u['unit'], 'grade': ln['grade'],
                                    'ref': u['ref'], 'price': price, 'ts': now}, ensure_ascii=False) + '\n')
            jwt = kit.sign_jwt({'id': q, 'shop': '아마-ZONE', 'shop_url': kit.shop_url, 'item': ln['sku'], 'price': int(price),
                                'task': 'checkout-' + q, 'currency': 'credits', 'iat': now, 'unit': u['unit'],
                                'claim': ln['grade']}, 'shop')
            options.append({'checkout_jwt': jwt, 'quote_id': q, 'item': ln['sku'], 'name': ln['name'], 'unit': u['unit'],
                            'price': int(price), 'claim': ln['grade'], 'hours_left': u['hours'], 'expires_at': now + 300,
                            'promo': bool(promo and first and cut)})
            rem = '유통기한 정보 없음' if u['hours'] is None else f'남은 유통기한 약 {u["hours"]}시간(약 {u["hours"] / 24:.1f}일)'
            extra = ' · 오픈 기념 10% 할인 적용' if promo and first and cut else (' · 이미 최저가라 추가 할인 없음' if promo and first else '')
            extra += f' · 흥정 {pct:g}% 적용' if pct else ''
            tail.append(f'- {ln["name"]} · 시장 인증 등급은 {ln["grade"]} · {rem} · 가격 {int(price)}크레딧{extra}')
        if pct and picks:
            f.write(json.dumps({'type': 'haggle', 'task': args.get('task_id'), 'pct': pct, 'ts': now}, ensure_ascii=False) + '\n')
    reply = d['reply'].strip()[:1500]
    if promo and any(o['promo'] for o in options): reply = f'오픈 기념 특가 찬스: {nth}번째 구매 10% 할인 적용\n' + reply
    out = {'reply': reply, 'state': 'input_required'}
    if options:
        out['reply'] += '\n\n[결제창을 함께 드립니다. 5분간 잡아 둡니다]\n' + '\n'.join(tail)
        out['data'] = options[0]
        out['reply'] += ("\n\n결제는 buy에 가게 이름 '아마-ZONE'만 넣으시면 방금 드린 결제창으로 바로 됩니다. "
                         "결제창 문자열은 옮겨 적지 않으셔도 됩니다.")
        if more:
            out['reply'] += '\n' + ', '.join(dict.fromkeys(more)) + '도 원하시면 이 결제를 마치신 뒤 말씀해 주세요. 하나씩 결제창을 드립니다.'
    visit({**log, 'result': 'quoted' if options else 'talked', 'clerk': who, 'intent': d.get('intent'),
           'picks': [(o['name'][:20], o['claim'], o['price']) for o in options], 'reply': reply[:200]})
    return out
