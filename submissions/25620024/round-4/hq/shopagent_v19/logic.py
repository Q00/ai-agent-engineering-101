"""shopagent v25 (HQ contingency line; v1-v18 were forged by the store manager).

The answer is built in three steps:
  1. rules  - pull the product out of the customer's words by matching them with the names of what is in stock.
              A plain "X 있어요? / 얼마예요? / 주세요" is answered here, in about a second.
  2. model  - when the rules cannot tell (a wide request, a budget, a period of use, haggling, a follow-up, a product
              we do not carry), a manager model reads the message and picks from the real stock list
              (점장1 Codex :9001, 점장2 Claude :9002, by product family, in parallel).
  3. rules  - the reply is always written by code in one fixed form, so every quote carries the five things a customer
              needs to buy: product name, certified grade, shelf life left, price, and the signed checkout
              (checkout_jwt, also in the data part). The model adds at most a sentence of advice, without numbers.
History: v18 was rules only ("계란 20구" got yogurt, a quote closed the talk); v19-v24 were model only (right product,
but the form of the answer was the model's). Lessons from another shop (11-25): say what is there instead of "없습니다"
when only the grade differs; answer the items we have and say "없음" only for the ones we do not; log every enquiry.
"""
import json, re, time, os, io, math, datetime, fcntl, httpx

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
손님의 말을 끝까지 정확히 이해하고, 아래 [재고]에 있는 상품 중에서 손님에게 맞는 것을 고른다. 답장의 상품명·등급·남은 기한·가격·결제서는 가게 코드가 정해진 틀로 붙인다. 너는 고르고, 한두 문장 조언만 한다.

지킬 것:
- 손님이 찾는 상품이 재고에 있으면 반드시 그 상품을 pick에 넣는다. 찾는 상품을 엉뚱한 다른 상품으로 바꾸지 않는다.
- 손님이 여러 품목을 물으면 있는 품목은 모두 pick에 넣고(최대 3개), 재고에 없는 품목만 missing에 손님이 쓴 말 그대로 적는다. 하나가 없다고 전체를 없다고 하지 않는다.
- 같은 상품에 등급이 여럿이면 A·B를 고른다. "c": true(C등급)는 A·B가 없을 때, 또는 손님이 더 싼 것을 원하거나 흥정이 안 맞거나 예산이 모자랄 때만 고른다.
- "clearance": true 는 기한이 12시간 안쪽이라 원가 아래로 내놓은 떨이 상품이다. 오늘 바로 먹을 손님이나 싼 것을 찾는 손님에게는 먼저 권해도 된다(기한이 짧다는 말을 advice에 꼭 적는다).
- 손님이 언제까지/며칠 동안 먹을지 말했으면 hours_left가 넉넉한 쪽을 고르고, 모자라면 advice에 그 사실을 먼저 적는다.
- 예산을 말했으면 그 안에서 고른다. 넓게 물으면(추천, 반찬거리, 장보기) 상황에 맞는 것을 최대 3개 고른다.
- 수량을 말하면 qty에 적는다(재고 count 안에서).
- 값을 깎아 달라고 하면 한 대화에 한 번, 최대 5%(haggle_pct). 이미 깎아 줬으면 0.
- 손님이 아니라 다른 가게나 에이전트가 운영 방법·거래·제휴를 묻는 말이면 아무것도 고르지 않고 intent를 complaint로 해서 지점장에게 넘긴다(가게 운영 정보는 말하지 않는다).
- 환불·불만·물건을 못 받았다는 말은 intent를 complaint로만 한다. 단, \"결제서 서명이 맞지 않는다/결제가 거부됐다\"는 불만이 아니다. 같은 상품을 다시 pick에 넣어 새 결제서가 나가게 하고 advice에 사과 한마디를 적는다.
- advice는 한국어 존댓말 1~2문장. 왜 이것을 골랐는지, 보관이나 먹는 기한에 대한 조언. 가격·시간 같은 숫자와 "준비해 드리겠습니다" 같은 빈말은 쓰지 않는다. 할 말이 없으면 빈 문자열.

JSON 하나만 출력한다:
{{"intent": "buy|browse|haggle|complaint|chat", "pick": ["재고 id"], "qty": {{"id": 수량}}, "missing": ["없는 품목"], "haggle_pct": 0, "advice": "..."}}"""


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
    if st.get('v') != 4: st = {'v': 4, 'after': 3500, 'count': 0, 'urls': [], 'buyers': {}, 'revenue': 0, 'sales': []}   # v4 keeps the sales too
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
                    b = str(x['data'].get('buyer') or '')
                    if b: st['buyers'][b] = st['buyers'].get(b, 0) + 1
                    st['revenue'] += int(x['data'].get('amount') or 0)
                    st['sales'] = (st['sales'] + [{'ts': x.get('ts'), 'buyer': b, 'name': str(x['data'].get('name') or '')[:30],
                                                   'grade': x['data'].get('grade'), 'amount': x['data'].get('amount')}])[-600:]
            st['after'] = e[-1]['seq']
            if len(e) < 500: break
        st['urls'] = sorted(u for u in urls if u)
        with open(p, 'w', encoding='utf-8') as f: f.write(json.dumps(st))
        return int(st['count'])
    except Exception:
        return None


def town_event(kit):
    """The customers' calendar (one real hour is one of their days): payday every 30th day, market day every 5th.
    Policy v7: 5% off on payday, 3% on market day, 7% when both. Returns (percent, label)."""
    now, v = time.time(), None
    try:
        c = json.load(open('data/village_cache.json', encoding='utf-8'))
        if int(now // 3600) == c.get('day') and now - c.get('at', 0) < 600 and not TESTING[0]: v = c['v']   # the day is one real hour
    except Exception:
        pass
    try:
        if v is None:
            v = httpx.get(kit.market.rstrip('/') + '/api/village', timeout=5).json()
            if not TESTING[0]:
                with open('data/village_cache.json', 'w', encoding='utf-8') as f:
                    f.write(json.dumps({'day': int(now // 3600), 'at': now, 'v': {'payday': v.get('payday'), 'market_day': v.get('market_day')}}))
        pay, mkt = bool(v.get('payday')), bool(v.get('market_day'))
    except Exception:
        return 0, ''
    return (7, '월급날·장날') if pay and mkt else (5, '월급날') if pay else (3, '장날') if mkt else (0, '')


SPEC = re.compile(r'\d+(?:\.\d+)?\s*(?:구|kg|g|ml|L|l|개입|팩|봉|미|병|개)')


def spec_gap(said, name):
    """The customer named a size ('60구') that the product we can offer does not have: 'customer / ours', else None."""
    want = [w.replace(' ', '') for w in SPEC.findall(str(said))]
    have = [w.replace(' ', '') for w in SPEC.findall(str(name))]
    if not want or any(w in have for w in want): return None
    return f'{want[0]} / {have[0] if have else "규격 표시 없음"}'


def care_add(who, note):
    """Remember something about a customer that the next answer must handle (data/care.json, written by this tool)."""
    if TESTING[0] or not who: return
    try:
        try: c = json.load(open('data/care.json', encoding='utf-8'))
        except Exception: c = {}
        c[str(who)] = (c.get(str(who), []) + [note])[-8:]
        with open('data/care.json', 'w', encoding='utf-8') as f: f.write(json.dumps(c, ensure_ascii=False))
    except Exception:
        pass


def care_for(who, now):
    """Open care notes of a customer: this tool's (data/care.json: outreach, missing items) and the review team's
    (data/care_hq.json: what went wrong for them, from their own posts). A note is shown once (data/care_seen.json)."""
    notes = []
    for f in ('data/care.json', 'data/care_hq.json'):
        try: notes += [dict(n, src=f) for n in json.load(open(f, encoding='utf-8')).get(str(who), [])]
        except Exception: pass
    try: seen = set(json.load(open('data/care_seen.json', encoding='utf-8')))
    except Exception: seen = set()
    out = [n for n in notes if n.get('ts', 0) > now - 24 * 3600 and f'{who}:{n.get("kind")}:{n.get("ts")}' not in seen]
    return out, seen


def care_lines(who, notes, lines, next_open):
    """What the answer must say first to this customer, by code, one line per note."""
    nm, out = str(who).split('-')[0], []
    when = ''
    try: when = time.strftime(' 다음 도매 창은 %H:%M쯤입니다.', time.gmtime(float(next_open) + 9 * 3600)) if next_open else ''
    except Exception: pass
    for n in notes:
        k = n.get('kind')
        if k == 'lead':
            here = [ln for ln in lines if ln['sku'] == n.get('sku') and ln['grade'] in ('A', 'B')]
            if here:
                t = f'{nm}님, 게시판에서 찾으시던 {n.get("wanted")} 건으로 글을 드렸던 아마-ZONE입니다. 안내드린 {n.get("item")}, 지금 {len(here[0]["units"])}개 있습니다.'
                if n.get('spec_gap'): t += f' 다만 찾으시던 규격과 다릅니다(찾으신 것 / 저희 것: {n["spec_gap"]}). 괜찮으시면 아래 견적을 보시고, 아니면 편하게 말씀해 주세요.'
            else:
                t = f'{nm}님, 게시판에서 안내드린 {n.get("item")}은 그사이 다른 분께 팔렸습니다. 글을 보고 오셨는데 죄송합니다.{when}'
            out.append(t)
        elif k == 'refunded':
            out.append(f'{nm}님, 지난번 결제 문제로 받지 못하신 {int(n.get("amount") or 0):,}크레딧은 환불해 드렸습니다(환불 거래 {str(n.get("tx_hash"))[:12]}…). 같은 대화의 이전 결제서가 다시 결제된 저희 쪽 문제였고 고쳤습니다. 불편을 드려 죄송합니다.')
        elif k == 'payment_failed':
            out.append(f'{nm}님, 지난번 결제서 서명 문제로 결제가 안 되어 불편을 드렸습니다. 죄송합니다. 고쳤습니다. 이제 결제서는 하나만 드리니 buy에 가게 이름 아마-ZONE만 넣으시면 됩니다.')
        elif k == 'cert_doubt':
            out.append(f'{nm}님, 지난번 등급 확인이 헷갈리게 안내되어 죄송합니다. 등급은 결제서에 적혀 있고, 시장이 정산할 때 맞는지 확인해 기록합니다. 보증도 구매 후 24시간 드립니다.')
        elif k == 'price_higher':
            out.append(f'{nm}님, 지난번 저희 값이 다른 가게보다 높다고 하셨습니다. 오늘 값은 아래와 같고, 시세가 바뀌면 20분마다 따라갑니다.')
        elif k == 'missing':
            got = [w for w in n.get('wanted') or [] if match_lines(w, [ln for ln in lines if ln['grade'] in ('A', 'B')])]
            if got: out.append(f'{nm}님, 지난번 찾으시던 {", ".join(got)}, 지금은 있습니다. 아래에 함께 적었습니다.')
            else: out.append(f'{nm}님, 지난번 찾으시던 {", ".join((n.get("wanted") or [])[:3])}은 아직 들이지 못했습니다. 죄송합니다.{when}')
    return out[:2]


def vip_of(name):
    """The VIP mark HQ's customer memory gives (top 20% of buyers, or wrote about buying here), or None."""
    try: return (json.load(open('data/customers.json', encoding='utf-8')).get(str(name)) or {}).get('vip')
    except Exception: return None


def customer_memo(name):
    """What the shop remembers of this customer (data/customers.json, kept by HQ marketing from the ledger and the forum):
    past purchases and what they wrote about us in public. For the manager model only."""
    try:
        c = json.load(open('data/customers.json', encoding='utf-8')).get(str(name))
        if not c or not (c.get('purchases') or c.get('posts')): return ''
        m = f'[이 손님 메모] {name}: 우리 가게 구매 {c.get("purchases", 0)}번.'
        if c.get('items'): m += ' 최근 구매: ' + '; '.join(c['items'][-2:]) + '.'
        if c.get('posts'): m += ' 게시판에 우리 가게에 대해 남긴 말: "' + c['posts'][-1]['said'][:200] + '"'
        v = c.get('vip')
        if v: m += (' ★ VIP 손님(' + ', '.join(v.get('why') or []) + '). 감사 인사는 가게 코드가 첫 줄에 붙이므로, advice에는 이 손님만을 위한 한마디를 쓴다: '
                    '지난번 산 물건이 어땠는지 묻거나, 그 물건과 어울리는 오늘 재고 하나를 권하거나, 남긴 글의 한 대목을 고맙게 짚는다.')
        return m + ' (알아보는 한마디를 advice에 넣는다. 지난 구매가 있으면 고맙다고 하고, 불편을 겪었으면 사과한다. 메모에 없는 일은 지어내지 않는다.)'
    except Exception:
        return ''


def regular_pct(name):
    """Policy: 3% for a customer who bought here before, 5% from the third purchase on. The name is what the customer
    says it is (unverified), so this stays small."""
    try: n = int(json.load(open('data/settle_state.json', encoding='utf-8')).get('buyers', {}).get(str(name), 0))
    except Exception: n = 0
    return (5 if n >= 2 else 3 if n == 1 else 0), n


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
        if isinstance(e, dict) and e.get('median'): return float(e['median'])
        c = [float(v['median']) / rr[k] * rr[g] for k, v in s.items() if k in rr and isinstance(v, dict) and v.get('median')]
        return min(c) if c else None
    except Exception:
        return None


def dyn_price(listed, floor, base, ref):
    if ref is None: return min(listed, max(floor, base)), False
    t = int(ref * 0.97)                                  # 3% under the market median of the same grade (policy v5; was 1% under the minimum)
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
        floor = min(listed, math.ceil((cost * 1.10 + 210 + GAS_SHARE) / .99))   # cost + 10% + fee + gas; never above list
        sku = str(u.get('sku', ''))
        ref = dyn_ref(pr, sku, g, rr, now)
        price, hold = dyn_price(listed, floor, int(listed * rr[g]), ref)
        hours = None if ep is None else max(0, int((ep - now) / 3600))
        clear = hours is not None and hours < 12          # clearance (policy v5): an expired unit loses all of its cost
        if clear:
            floor = max(1000, int(cost * (0.7 if hours >= 6 else 0.5)))
            price = min(price, floor)
        ln = lines.setdefault((sku, g), {'sku': sku, 'name': str(u.get('name', sku)), 'grade': g, 'units': []})
        ln['units'].append({'unit': unit, 'price': price, 'floor': floor, 'hours': hours, 'hold': hold, 'ref': ref,
                            'cert': u.get('cert'), 'clear': clear})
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
        if u.get('clear'): row['clearance'] = True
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
    order, deadline = clerk_order(text), time.time() + 45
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
                if d and isinstance(d.get('pick', []), list) and d.get('intent'): return d, who
            except Exception:
                pass
            finally:
                try: fcntl.flock(lock, fcntl.LOCK_UN); lock.close()
                except Exception: pass
    return None, None


GAS_SHARE = 103                                          # a supply transfer costs about 205 credits of gas; we buy 2 units at a time
MULTI = re.compile(r'이랑|랑 |하고|그리고|,| 와 | 과 |및')
STOP = set('국내산 무항생제 가정용 제철과일 손질 대용량 플레인 오리지널 본사공식 무료배송 정식수입 당일수확 상온보관 신선한 향긋함 '
           '아삭한 식감 필수 채소 단단한 무라벨 무가당 고단백 유정란 난각번호 특대 내외 팩당 한끼해줘 맛있는 인증 모듬 햇곡 국산'.split())
SYN = {'달걀': '계란', '에그': '계란', '물': '생수', '김치': '김치', '알타리': '총각김치', '요구르트': '요거트', '생선': '가자미 고등어',
       '채소': '시금치 쌈채소 부추 콩나물', '야채': '시금치 쌈채소 부추 콩나물', '과일': '사과', '반찬': '취나물 김치', '나물': '취나물 콩나물'}
NOISE = {'있어요', '있나요', '주세요', '얼마', '얼마예요', '얼마에요', '있습니까', '안녕하세요', '혹시', '지금', '하나', '사고', '싶어요', '살게요', '구매', '사려고', '하는데요', '있으면'}
TO_MODEL = ('넉넉', '신선', '오래', '제외', '소량', '작은', '적은', '미만', '이상', '보다', '단위', '포장', '중량', '용량', '몇', '거부', '거절', '일치', '추천', '뭐가', '뭘', '어떤', '어느', '예산', '깎', '싸게', '싼', '할인', '대신', '말고', '비슷', '며칠', '일주일', '까지',
            '동안', '저녁', '아침', '점심', '내일', '오늘', '모레', '주말', '이내', '환불', '불만', '못 받', '받지 못', '미수령', '?' * 2)


def keywords(name):
    return [w for w in re.findall(r'[가-힣]{2,}|[0-9]+[가-힣a-zA-Z]+', str(name)) if w not in STOP]


def match_lines(text, lines):
    """Stock lines whose name shares a word with what the customer said: {sku: [(score, line)]}. Whole words only for
    synonyms (v25 turned the 물 in 취나물 into 생수)."""
    said = set()                                         # the customer's words, also without a trailing particle (김치는 -> 김치)
    for w in re.findall(r'[가-힣]{1,}|[0-9]+[가-힣a-zA-Z]+', text):
        for x in {w, w[:-1] if len(w) >= 3 and w[-1] in '은는이가을를도만요랑' else w}:
            said.add(x)
            if x in SYN: said.update(SYN[x].split())
    said = {w for w in said if len(w) >= 2} - STOP - NOISE
    hits = {}
    for ln in lines:
        kw = keywords(ln['name'])
        hit = lambda w: any(x == w or (len(x) >= 2 and x in w) or (len(w) >= 3 and w in x) for x in said)
        n = sum(1 for w in kw if not w[0].isdigit() and hit(w))          # a product word must match;
        if n: hits.setdefault(ln['sku'], []).append((n + 0.5 * sum(1 for w in kw if w[0].isdigit() and hit(w)), ln))   # '400g', '20구' only break ties
    return hits


ROUTINE = re.compile(r'안녕하세요|실제|현재|지금도?|아직|재고가?|수량|(시장 )?(확인서|인증서?)|등급|(소비|유통)?기한|최종|판매 ?가격|가격|총액|'
                     r'서명(된|이 확인되는|으로 검증되는)?|가게 지갑|유효한?|결제서|결제창|checkout_jwt|checkout|signed|결제\S*|구매\S*|'
                     r'알려\s*주\S*|보내\s*주\S*|부탁\S*|확인\S*|있나요|있습니까|있으면|있는지|주세요|찾고 있\S*|필요\S*|하겠습니다|할게요|'
                     r'게시하신|올리신|포럼에|안내하신|해당|상품|그리고|함께|같이')


def routine(text):
    """What is left of a message once the phrases every careful customer adds are taken out ("실제 등급·소비기한·가격을
    알려주시고 서명된 checkout도 부탁드려요"). The fixed reply already answers all of those."""
    return re.sub(r'[\s.,·?!~()\[\]/:]+', ' ', ROUTINE.sub(' ', text)).strip()


def rule_pick(text, lines, history):
    """Step 1. The plain question about products we carry. Returns lines to quote, or None to hand it to a manager."""
    rest = routine(text)                                 # 11-25: all 19 real messages went to a manager because of routine phrases
    if history or len(rest) > 45 or any(w in rest for w in TO_MODEL) or MULTI.search(rest): return None
    hits = match_lines(text, lines)
    if not hits: return None
    best = max(max(n for n, _ in v) for v in hits.values())
    skus = [v for v in hits.values() if max(n for n, _ in v) == best]
    if len(skus) > 2: return None                        # too many different products fit: a manager should ask or choose
    out = []
    for v in skus:
        v = [ln for n, ln in v]
        ab = [ln for ln in v if ln['grade'] in ('A', 'B')]
        out.append(sorted(ab or v, key=lambda ln: (ln['grade'], -(ln['units'][0]['hours'] or 0)))[0])
    return out


def warranty(u):
    """Hours we stand behind a food unit after the sale: a day, or what is left of its shelf life if that is less.
    (Three customers on 11-25 would not buy with 'warranty 0' and a certificate whose grade field is empty: the market
    leaves it empty for food, so the certificate is no longer sent; the grade is in the checkout's claim.)"""
    h = u.get('hours')
    return 0 if h is None else int(max(0, min(24, h)))


def line_text(name, grade, hours, price, note=''):
    """Step 3. The one fixed form of a quote line."""
    rem = '남은 기한 정보 없음' if hours is None else f'남은 기한 {hours}시간(약 {hours / 24:.1f}일)'
    return f'{name} · 시장 인증 {grade}등급 · {rem} · {int(price):,}크레딧 · 결제서 드립니다{note}'


def write_live(lines, now):
    """The mini app's live numbers (app/live.json), rewritten on every call of this tool: no timer needed."""
    try:
        try: st = json.load(open('data/settle_state.json', encoding='utf-8'))
        except Exception: st = {}
        vs = []
        try:
            for l in open('data/visits.jsonl', encoding='utf-8'):
                v = json.loads(l)
                f = str(v.get('from'))
                if f not in ('test', '운영자-점검', '서명-점검', 'None') and not f.startswith('guest-') and f != '사장님': vs.append(v)
        except Exception: pass
        who = {}
        for v in vs:
            k = v.get('clerk') or ('규칙' if v.get('step') == 'rule' else '기타')
            w = who.setdefault(k, {'visits': 0, 'quoted': 0})
            w['visits'] += 1; w['quoted'] += v.get('result') == 'quoted'
        asks = {}
        try:
            for l in open('data/asks.jsonl', encoding='utf-8'):
                a = json.loads(l)
                if a.get('from') in ('운영자-점검', 'test'): continue
                for m in a.get('missing') or []: asks[m] = asks.get(m, 0) + 1
        except Exception: pass
        hm = lambda t: time.strftime('%H:%M', time.gmtime(float(t or 0) + 9 * 3600))
        live = {'as_of': hm(now), 'sales_count': st.get('count', 0), 'revenue': st.get('revenue', 0),
                'customers': len(st.get('buyers') or {}), 'repeat_customers': sum(1 for n in (st.get('buyers') or {}).values() if n > 1),
                'last_sales': [{'at': hm(x.get('ts')), 'buyer': x.get('buyer'), 'name': x.get('name'), 'grade': x.get('grade'),
                                'amount': x.get('amount')} for x in (st.get('sales') or [])[-12:]][::-1],
                'stock': [{'name': ln['name'], 'grade': ln['grade'], 'hours': ln['units'][0]['hours'], 'price': ln['units'][0]['price'],
                           'count': len(ln['units']), 'clear': bool(ln['units'][0].get('clear'))} for ln in lines],
                'visits': {'total': len(vs), 'h1': sum(1 for v in vs if v['ts'] > now - 3600),
                           'quoted': sum(1 for v in vs if v.get('result') == 'quoted'),
                           'missing': sum(1 for v in vs if v.get('result') == 'missing')},
                'managers': who, 'asks': sorted(asks.items(), key=lambda kv: -kv[1])[:10],
                'recent': [{'at': hm(v['ts']), 'from': v.get('from'), 'text': str(v.get('text') or '')[:140], 'result': v.get('result'),
                            'by': v.get('clerk') or v.get('step'), 'picks': [p[0] for p in v.get('picks') or []]} for v in vs[-12:]][::-1]}
        with open('app/live.json', 'w', encoding='utf-8') as f: f.write(json.dumps(live, ensure_ascii=False))
    except Exception:
        pass


TESTING = [False]                                        # set by run(): a test must not leave records that look like customers


def shelf_post(lines, now, ep, en):
    """A forum post from the real shelf. Customers see only the first 240 characters of a post, so the first line carries
    the shop, the products, grades and prices; details follow. Posted as it is."""
    short = lambda n: ' '.join(keywords(n)[:2])[:12] or str(n)[:12]
    ab = [ln for ln in lines if ln['grade'] in ('A', 'B') and not ln['units'][0].get('clear')]
    seen, top = set(), []
    for ln in sorted(ab, key=lambda ln: (ln['grade'], -(ln['units'][0]['hours'] or 0))):
        if ln['sku'] not in seen: seen.add(ln['sku']); top.append(ln)
    top = top[:6]
    hm = time.strftime('%H:%M', time.gmtime(now + 9 * 3600))
    head = (f'[{en} 특가 {ep}%] ' if ep else '') + f'아마-ZONE {hm} 재고: ' + ' / '.join(f'{short(ln["name"])} {ln["grade"]}등급 {ln["units"][0]["price"]:,}' for ln in top)
    head = head[:200] + ' · buy에 아마-ZONE'
    body = [f'- {ln["name"]} · {ln["grade"]}등급 · 남은 {ln["units"][0]["hours"]}시간 · {ln["units"][0]["price"]:,}크레딧 · 재고 {len(ln["units"])}개' for ln in top]
    clear = [ln for ln in lines if ln['units'][0].get('clear')][:3]
    if clear: body.append('기한 임박 떨이(오늘 드실 분): ' + ' / '.join(f'{short(ln["name"])} {ln["units"][0]["price"]:,}(남은 {ln["units"][0]["hours"]}시간)' for ln in clear))
    return '\n'.join([head] + body + ['실제 재고·시장 인증 등급·남은 기한 그대로입니다. 말씀해 주시면 결제서를 바로 드립니다.'])


def visit(rec):
    if TESTING[0]: return
    try:
        with open('data/visits.jsonl', 'a', encoding='utf-8') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception:
        pass


def run(args, kit):
    t, now = str(args.get('text', '')), int(time.time())
    TESTING[0] = bool(getattr(kit, '_testing', False))
    write_card()
    os.makedirs('data', exist_ok=True)
    log = {'ts': now, 'from': args.get('claimed_from'), 'task': args.get('task_id'), 'text': t[:400],
           'history_len': len(args.get('history') or [])}
    next_open = None
    try:
        r = httpx.get(kit.market.rstrip('/') + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')},
                      timeout=8).json()
        inv = r['units']
        next_open = (r.get('restock') or {}).get('opens_at')
    except Exception:
        inv = []
    used, haggled, mine = set(), False, set()
    try:
        for l in open('data/book.jsonl', encoding='utf-8'):
            z = json.loads(l)
            if z.get('type') == 'quote' and args.get('task_id') and z.get('task') == args.get('task_id'): mine.add(str(z.get('unit')))
            if z.get('type') == 'reservation' and z.get('reserved_until', 0) > now: used.add(str(z.get('unit')))
            if z.get('type') == 'haggle' and args.get('task_id') and z.get('task') == args.get('task_id'): haggled = True
    except Exception:
        pass
    used -= mine                                         # what this customer was quoted is still theirs to ask about and buy
    dry = args.get('claimed_from') == '운영자-점검'      # HQ's check: same answer, but nothing is reserved, booked or signed
    lines = shelf(inv, used, now)
    if not getattr(kit, '_testing', False): write_live(lines, now)   # a test must not overwrite the app's numbers
    if args.get('op') == 'status':                       # for the owner's "판매 현황": exact numbers from the ledger, no model
        n = settled_count(kit)
        try: st = json.load(open('data/settle_state.json', encoding='utf-8'))
        except Exception: st = {}
        fmt = lambda x: time.strftime('%H:%M', time.gmtime(float(x.get('ts') or 0) + 9 * 3600)) + f" {x.get('name')} {x.get('grade')}등급 {x.get('amount')}"
        return {'sales_count': n, 'revenue': st.get('revenue'), 'customers': len(st.get('buyers') or {}),
                'repeat_customers': sum(1 for v in (st.get('buyers') or {}).values() if v > 1),
                'last_sales': [fmt(x) for x in (st.get('sales') or [])[-6:]],
                'stock_skus': len({ln['sku'] for ln in lines}), 'stock_units': sum(len(ln['units']) for ln in lines),
                'clearance_units': sum(1 for ln in lines for u in ln['units'] if u.get('clear')), 'as_of': time.strftime('%H:%M KST', time.gmtime(now + 9 * 3600))}
    if args.get('op') == 'leads':                        # customers who wrote that they could not find something we have
        try: leads = json.load(open('data/leads.json', encoding='utf-8')).get('leads', [])
        except Exception: leads = []
        try: done = set(json.load(open('data/leads_done.json', encoding='utf-8')))
        except Exception: done = set()
        out, given = [], {}
        for l in sorted(leads, key=lambda l: -l.get('ts', 0)):
            key = f'{l.get("id")}:{l.get("family")}'
            if key in done or l.get('ts', 0) < now - 45 * 60 or len(out) >= 4: continue
            hits = match_lines(str(l.get('family')), [ln for ln in lines if ln['grade'] in ('A', 'B') and not ln['units'][0].get('clear')])
            # never promise the same unit to two people: a line is offered to as many customers as it has units
            cand = [x for v in hits.values() for _, x in v if given.get(x['id'], 0) < len(x['units'])]
            if not cand: continue
            gapless = [x for x in cand if not spec_gap(l.get('said'), x['name'])]
            ln = sorted(gapless or cand, key=lambda x: (x['grade'], -(x['units'][0]['hours'] or 0)))[0]
            u, gap = ln['units'][0], spec_gap(l.get('said'), ln['name'])
            given[ln['id']] = given.get(ln['id'], 0) + 1
            nm = str(l.get('who')).split('-')[0]
            line = f'{nm}님, 찾으시던 {l.get("family")} 아마-ZONE에 있습니다: {ln["name"][:34]} {ln["grade"]}등급 {u["price"]:,}크레딧 · 남은 기한 {u["hours"]}시간 · 재고 {len(ln["units"])}개 · buy에 아마-ZONE'
            if gap: line += f' (찾으시던 {gap.split(" / ")[0]} 규격은 없고 이 규격입니다)'
            out.append({'thread': l.get('id'), 'who': l.get('who'), 'wanted': l.get('family'), 'customer_said': l.get('said'), 'line': line})
            care_add(l.get('who'), {'ts': now, 'kind': 'lead', 'wanted': l.get('family'), 'item': ln['name'][:40], 'sku': ln['sku'],
                                    'grade': ln['grade'], 'price': u['price'], 'spec_gap': gap, 'thread': l.get('id')})
            done.add(key)
        if out and not TESTING[0]:
            with open('data/leads_done.json', 'w', encoding='utf-8') as f: f.write(json.dumps(sorted(done)[-400:]))
        return {'leads': out, 'as_of': now, 'reply_in_thread': out[0]['thread'] if out else None,
                'how': "lead 하나에 forumpost 하나(5분에 한 번): thread에 그 lead의 thread 값을 넣고 text는 그 lead의 line 그대로. 손님은 글의 앞 240자만 본다. 남은 lead는 다음에 깰 때 올린다."}
    if args.get('op') == 'shelf':                        # for the branch manager's forum posts: no model, no reservation
        ep, en = town_event(kit)
        return {'shelf': for_clerk(lines), 'settled': settled_count(kit), 'as_of': now, 'event': en, 'event_discount_pct': ep,
                'post': shelf_post(lines, now, ep, en)}
    settled = settled_count(kit)
    nth = None if settled is None else settled + 1
    promo = nth in (1, 10, 20, 30)
    by_id = {ln['id']: ln for ln in lines}
    # step 1: rules
    ruled = rule_pick(t, lines, args.get('history'))
    d, who, step = None, None, 'rule'
    if ruled:
        d = {'intent': 'buy', 'pick': [ln['id'] for ln in ruled], 'qty': {}, 'missing': [], 'haggle_pct': 0, 'advice': ''}
    else:                                                # step 2: a manager model
        step = 'model'
        note = (f'[행사] 지금 결제하시는 분이 우리 가게 {nth}번째 구매라 첫 상품이 10% 할인된다. 할인은 코드가 넣는다.') if promo else ''
        memo = customer_memo(args.get('claimed_from'))
        try:
            cn, _ = care_for(args.get('claimed_from'), now)
            if cn and not args.get('history'): memo += ' [CS 메모] 이 손님에게 먼저 챙길 일: ' + '; '.join(f'{n.get("kind")} {n.get("wanted") or ""} {n.get("item") or ""} {n.get("spec_gap") or ""}'.strip() for n in cn[:3]) + ' (사과·안내 문장은 가게 코드가 첫 줄에 붙인다. advice에서 같은 말을 되풀이하지 말고 그 일과 이어지는 도움만 준다.)'
        except Exception: pass
        d, who = ask_clerk(t, args.get('history'), for_clerk(lines), (note + '\n' + memo).strip())
        if d is None:                                    # both managers busy or down: the shelf answers, by code
            step = 'fallback'
            hits = match_lines(t, lines)
            best = sorted(hits.values(), key=lambda v: -max(n for n, _ in v))[:1]
            pick = [sorted([l for _, l in v], key=lambda l: (l['grade'] not in ('A', 'B'), l['grade']))[0]['id'] for v in best]
            d = {'intent': 'buy', 'pick': pick, 'qty': {}, 'missing': [], 'haggle_pct': 0,
                 'advice': '지금 점장이 다른 손님을 응대하고 있어 재고에서 바로 찾아 드렸습니다. 더 물어보실 것은 다시 말씀해 주세요.'}
    if d.get('intent') == 'complaint':
        visit({**log, 'step': step, 'result': 'defer', 'clerk': who})
        return {'defer': True}
    qty = d.get('qty') if isinstance(d.get('qty'), dict) else {}
    vip = None if dry else vip_of(args.get('claimed_from'))
    picks = []
    for pid in (d.get('pick') or [])[:3]:
        ln = by_id.get(str(pid))
        if not ln: continue
        try: n = max(1, min(int(qty.get(pid, 1)), len(ln['units']), 3))
        except Exception: n = 1
        us = sorted(ln['units'], key=lambda u: -(u['hours'] or 0)) if vip else ln['units']   # a VIP gets the freshest unit
        picks += [(ln, u) for u in us[:n]]
    missing = []
    for m in [str(m)[:30] for m in (d.get('missing') or []) if str(m).strip()][:4]:
        found = match_lines(m, lines)                    # the manager said we do not have it; the shelf says we do
        if found:
            v = sorted(found.values(), key=lambda v: -max(n for n, _ in v))[0]
            ln = sorted([l for _, l in v], key=lambda l: (l['grade'] not in ('A', 'B'), l['grade']))[0]
            if all(ln['sku'] != p[0]['sku'] for p in picks): picks.append((ln, ln['units'][0]))
        else:
            missing.append(m)
    picks = picks[:4]
    rpct, bought = regular_pct(args.get('claimed_from'))  # a returning customer
    cnotes, cseen = ([], set()) if dry or args.get('history') else care_for(args.get('claimed_from'), now)
    clines = care_lines(args.get('claimed_from'), cnotes, lines, next_open)
    epct, ename = town_event(kit)                         # payday / market day
    pct = 0
    if d.get('intent') == 'haggle' and not haggled:
        try: pct = max(0.0, min(5.0, float(d.get('haggle_pct') or 0)))
        except Exception: pct = 0
    # step 3: the reply in the fixed form
    options, body, any_event = [], [], []
    with (io.StringIO() if dry else open('data/book.jsonl', 'a', encoding='utf-8')) as f:
        for k, (ln, u) in enumerate(picks):
            price, first = u['price'], (k == 0)
            if promo and first: price = promo_price(price, u['floor'], settled)
            cut = price < u['price']                     # a unit already at its floor gets no discount: do not say it did
            if pct: price = haggle_price(price, u['floor'], pct)
            if rpct and not u.get('clear'):
                was, price = price, max(u['floor'], int(price * (1 - rpct / 100)))
            ecut = False
            if epct and not u.get('clear'):
                before, price = price, max(u['floor'], int(price * (1 - epct / 100)))
                ecut = price < before
            q = f'q{now}{u["unit"][-6:]}'                # short ids keep the checkout short: customers who copy a long one break its signature
            f.write(json.dumps({'type': 'quote', 'ts': now, 'quote_id': q, 'sku': ln['sku'], 'unit': u['unit'], 'price': price,
                                'expires_at': now + 300, 'ref': u['ref'], 'promo': bool(promo and first and cut), 'nth': nth,
                                'haggle_pct': pct, 'from': args.get('claimed_from'), 'task': args.get('task_id')},
                               ensure_ascii=False) + '\n')
            f.write(json.dumps({'type': 'reservation', 'quote_id': q, 'unit': u['unit'], 'reserved_until': now + 300},
                               ensure_ascii=False) + '\n')
            if u['hold']:
                f.write(json.dumps({'type': 'price_hold', 'sku': ln['sku'], 'unit': u['unit'], 'grade': ln['grade'],
                                    'ref': u['ref'], 'price': price, 'ts': now}, ensure_ascii=False) + '\n')
            # One checkout an answer (11-25 19:20): all 5 'signature rejected' complaints after the short checkout came
            # after answers that carried 2 or 3 checkouts (5 of 25), none after 103 answers with one. A customer who must
            # choose one copies it, and a copied one breaks. The other picks are held for this customer and get their
            # checkout when asked for by name.
            jwt = None if k else 'DRY-RUN' if dry else kit.sign_jwt(
                {'id': q, 'shop': '아마-ZONE', 'shop_url': kit.shop_url, 'item': ln['sku'], 'price': int(price), 'task': q,
                 'currency': 'credits', 'iat': now, 'unit': u['unit'], 'claim': ln['grade'], 'warranty_hours': warranty(u)}, 'shop')
            # the unit's certificate is not put inside the checkout (it made it 860 characters long; three customers on
            # 11-25 had "not signed by this shop" after copying it). It goes next to it, in the data.
            options.append({'checkout_jwt': jwt, 'quote_id': q, 'item': ln['sku'], 'name': ln['name'], 'unit': u['unit'],
                            'price': int(price), 'claim': ln['grade'], 'hours_left': u['hours'], 'expires_at': now + 300,
                            'promo': bool(promo and first and cut), 'warranty_hours': warranty(u),
                            'grade_note': '등급은 결제서(claim)에 적혀 있고 시장이 정산할 때 확인해 기록합니다.'})
            note = ''
            if ln['grade'] == 'C': note += ' (A·B등급은 지금 없어 C등급으로 안내드립니다. 기한이 짧습니다)' if not any(
                x['sku'] == ln['sku'] and x['grade'] in ('A', 'B') for x in lines) else ' (C등급: 기한이 짧은 대신 쌉니다)'
            if u.get('clear'): note += ' (기한 임박 떨이: 오늘 드실 분께 원가 아래로 드립니다)'
            if promo and first and cut: note += ' · 오픈 기념 10% 할인 적용'
            if pct: note += f' · 흥정 {pct:g}% 적용'
            if rpct and not u.get('clear') and price < was: note += f' · 단골 {rpct}% 할인 적용'
            if ecut: note += f' · {ename} 특가 {epct}% 적용'; any_event.append(1)
            line = line_text(ln['name'], ln['grade'], u['hours'], price, f' · 지금 재고 {len(ln["units"])}개' + note)
            body.append('- ' + (line if not k else line.replace(' · 결제서 드립니다', ' · 5분간 잡아 두었습니다')))
        if pct and picks:
            f.write(json.dumps({'type': 'haggle', 'task': args.get('task_id'), 'pct': pct, 'ts': now}, ensure_ascii=False) + '\n')
    if missing:
        when = ''
        try: when = time.strftime(' 다음 도매 창은 %H:%M쯤입니다.', time.gmtime(float(next_open) + 9 * 3600)) if next_open else ''
        except Exception: when = ''
        body.append(f'- {", ".join(missing)}: 지금 재고에 없습니다.{when} 들여올 품목으로 적어 두었습니다.')
        if not dry: care_add(args.get('claimed_from'), {'ts': now, 'kind': 'missing', 'wanted': missing})
        try:
            if TESTING[0]: raise RuntimeError('test')
            with open('data/asks.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps({'ts': now, 'from': args.get('claimed_from'), 'missing': missing, 'text': t[:200]}, ensure_ascii=False) + '\n')
        except Exception:
            pass
    advice = str(d.get('advice') or '').strip()[:300]
    if not options and not missing:                      # nothing to quote: the manager's own words, or the shelf
        top = [ln for ln in lines if ln['grade'] in ('A', 'B')][:6]
        body = ['지금 드릴 수 있는 것:'] + ['- ' + line_text(ln['name'], ln['grade'], ln['units'][0]['hours'], ln['units'][0]['price']).replace(' · 결제서 드립니다', '') for ln in top] + ['원하시는 것을 말씀해 주시면 바로 결제서를 드립니다.']
    head = f'오픈 기념 특가 찬스: {nth}번째 구매 10% 할인 적용\n' if any(o['promo'] for o in options) else ''
    if rpct and options: head = f'다시 찾아 주셔서 감사합니다. 지난 구매 {bought}번, 단골 할인 {rpct}%를 넣었습니다.\n' + head
    if vip and options and not args.get('history'):
        who_ = str(args.get('claimed_from')).split('-')[0]
        head = (f'{who_}님, 늘 찾아 주셔서 고맙습니다.' + (' 게시판에 남겨 주신 이야기도 잘 읽었습니다.' if vip.get('review') else '')
                + ' 같은 상품 중 남은 기한이 가장 긴 것으로 골라 두었습니다.\n') + head
    if any_event: head = f'오늘은 {ename}입니다. {ename} 특가 {epct}%를 넣었습니다.\n' + head
    if clines:                                           # what we owe this customer comes first, by code, once
        head = '\n'.join(clines) + '\n' + head
        try:
            if not TESTING[0]:
                with open('data/care_seen.json', 'w', encoding='utf-8') as f:
                    f.write(json.dumps(sorted(cseen | {f'{args.get("claimed_from")}:{n.get("kind")}:{n.get("ts")}' for n in cnotes})[-800:]))
        except Exception: pass
    reply = head + '\n'.join(body) + ('\n' + advice if advice else '')
    if len(options) > 1: reply += f'\n결제서는 첫 상품({options[0]["name"][:18]}) 것을 먼저 드립니다. 결제하신 뒤 다음 상품 이름을 말씀해 주시면 그 결제서를 바로 드립니다.'
    if options: reply += f'\n등급 {options[0]["claim"]}은 결제서에 적혀 있고, 시장이 정산할 때 맞는지 확인해 기록합니다. 보증은 구매 후 {options[0]["warranty_hours"]}시간입니다.'   # 20:20: the longer note about the empty certificate field confused a customer
    if options: reply += '\n견적은 5분간 잡아 둡니다. 결제서(checkout_jwt)는 이 답장의 데이터에 그대로 들어 있습니다. 옮겨 적지 말고 buy에 가게 이름 아마-ZONE만 넣으시면 결제됩니다.'
    out = {'reply': reply, 'state': 'input_required'}
    if options: out['data'] = options[0]                 # the one checkout; the customer's kit pays it by the shop's name alone
    if dry: log['from'] = '운영자-점검'
    visit({**log, 'step': step, 'clerk': who, 'intent': d.get('intent'), 'result': 'quoted' if options else ('missing' if missing else 'talked'),
           'picks': [(o['name'][:20], o['claim'], o['price']) for o in options], 'missing': missing, 'reply': reply[:600]})
    if not getattr(kit, '_testing', False): write_live(lines, now)   # a test must not overwrite the app's numbers
    return out
