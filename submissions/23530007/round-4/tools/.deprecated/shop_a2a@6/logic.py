import json, os, re, time, uuid, zlib
from datetime import datetime
import httpx

def _ld(p, d):
    try:
        v = json.load(open(p, encoding='utf-8'))
        return v if isinstance(v, type(d)) else d
    except Exception:
        return d

def _sv(p, o, kit):
    if kit.testing:
        return
    try:
        os.makedirs('state', exist_ok=True)
        t = p + '.tmp'
        json.dump(o, open(t, 'w', encoding='utf-8'), ensure_ascii=False)
        os.replace(t, p)
    except Exception:
        pass

def _ap(p, o, kit):
    if kit.testing:
        return
    try:
        os.makedirs('state', exist_ok=True)
        with open(p, 'a', encoding='utf-8') as f:
            f.write(json.dumps(o, ensure_ascii=False) + '\n')
    except Exception:
        pass

def _ts(e):
    if isinstance(e, (int, float)):
        return float(e)
    if isinstance(e, str) and e:
        try:
            return datetime.fromisoformat(e.replace('Z', '+00:00')).timestamp()
        except Exception:
            try:
                return float(e)
            except Exception:
                return 9e18
    return 9e18

def _food(u):
    return u.get('kind') == 'food' or u.get('category') == 'food'

def _floor(cost):
    p = int(cost * 1.08)
    while p - p // 100 - 210 < cost * 1.08:
        p += 1
    return p

def _price(u, arm, now, disc=False):
    lp = int(u['list_price'])
    e = _ts(u.get('expires_at'))
    g = u.get('grade')
    if _food(u) and e < 9e17:
        hrs = (e - now) / 3600.0
        tot = (e - _ts(u.get('supplied_at'))) / 3600.0 if _ts(u.get('supplied_at')) < 9e17 else 720
        if tot <= 168:
            m = {'A': 0.80, 'B': 0.70}.get(g, 0.58)
            if hrs < 6:
                m = 0.45
        else:
            d = hrs / 24
            m = 0.84 if d >= 14 else (0.72 if d >= 5 else 0.60)
    else:
        m = {'A': 0.84, 'B': 0.72}.get(g, 0.60)
    if arm:
        m -= 0.08
    p = int(round(lp * m / 10.0)) * 10
    if disc:
        p = int(round(p * 0.95 / 10.0)) * 10
    p = max(p, _floor(float(u.get('cost', 0) or 0)))
    return max(1, min(p, lp))

def _budget(text, data):
    for k in ('budget', 'max_price'):
        if isinstance(data.get(k), (int, float)):
            return 0, int(data[k])
    t = text.replace(',', '')
    m = re.search(r'(\d+)\s*만\s*(\d+)\s*천\s*원?', t)
    if m:
        return 0, int(m.group(1)) * 10000 + int(m.group(2)) * 1000
    m = re.search(r'(\d+(?:\.\d+)?)\s*(만|천)?\s*원\s*(대|이하|이내|안쪽|쯤|정도|미만|까지)?', t)
    if not m:
        return None
    v = int(float(m.group(1)) * (10000 if m.group(2) == '만' else 1000 if m.group(2) == '천' else 1))
    s = m.group(3)
    if s == '대':
        return v, v + (9999 if m.group(2) == '만' else 999)
    if s in ('쯤', '정도'):
        return 0, int(v * 1.1)
    return 0, v

STOP = ('있나', '있어', '있는', '있을', '있습', '주세요', '주실', '예산', '가격', '등급', '필요', '비슷', '하나', '정도', '이하', '이내', '종류', '알려', '얼마', '혹시', '사고', '싶어', '싶은', '해주', '보내', '결제', '재고', '소비', '기한', '서명', '영수', '판매', '가능', '안녕', '그리고', '아니', '중에', '으로', '에서', '그걸', '이것', '저것', '찾고', '찾아', '원해', '만원', '천원')
JUNK = {'신선', '고체', '기타', '식품', 'food', '제품', 'fresh', 'Fresh'}
ONE = set('쌀배귤김물밥떡콩무파면빵차꿀잼술')
JOSA = '은는이가을를도나의에로과와만랑'
SYN = {'과일': ['사과', '배', '감귤', '귤', '바나나', '포도', '과일'], '채소': ['채소', '야채', '양파', '감자', '당근', '콩나물', '부추', '쌈'], '야채': ['채소', '야채', '양파', '감자', '당근', '콩나물', '부추', '쌈'],
       '간식': ['과자', '빵', '쿠키', '간식'], '반찬': ['김치', '반찬'], '고기': ['고기', '삼겹', '닭', '소고기', '돼지'], '생선': ['생선', '고등어', '가자미'],
       '음료': ['음료', '주스', '생수', '콜라'], '생필품': ['휴지', '세제', '샴푸', '비누'], '잡곡': ['쌀', '잡곡'], '국수': ['라면', '국수', '면'], '간편식': ['간편', '즉석', '죽', '밥'],
       '계란': ['계란', '달걀', '유정란'], '달걀': ['계란', '달걀', '유정란']}

def _words(text):
    out = []
    for w in re.findall(r'[가-힣]+', text):
        cands = [w]
        if len(w) >= 3 and w[-1] in JOSA:
            cands.append(w[:-1])
        for c in cands:
            if c.startswith(STOP) or c in out:
                continue
            if len(c) >= 2 or c in ONE:
                out.append(c)
    return out

def _keys(u):
    ks = set()
    for part in re.split(r'[^0-9A-Za-z가-힣]+', str(u.get('name', '')) + ' ' + str(u.get('category', ''))):
        if len(part) >= 2 and not re.search(r'\d', part) and part not in JUNK:
            ks.add(part)
    return ks

def _find(units, text):
    sk = set(re.findall(r'G[0-9a-f]{6,10}', text))
    if sk:
        r = [u for u in units if u.get('sku') in sk]
        if r:
            return r
    ws = _words(text)
    res = []
    for u in units:
        hay = str(u.get('name', '')) + ' ' + str(u.get('category', ''))
        hit = set()
        for k in _keys(u):
            if k in text:
                hit.add(k)
        for w in ws:
            if w in hay:
                hit.add(w)
        sc = 2 * len(hit)
        for w, vs in SYN.items():
            if w in text and any(v in hay for v in vs):
                sc += 1
        if sc:
            res.append((sc, u))
    szs = re.findall(r'\d+(?:\.\d+)?\s*(?:kg|L|ml|g)', text, re.I)
    if szs and res:
        r2 = [(s, u) for s, u in res if any(z.replace(' ', '').lower() in str(u.get('name', '')).replace(' ', '').lower() for z in szs)]
        res = r2 or res
    res.sort(key=lambda x: (-x[0], _ts(x[1].get('expires_at'))))
    return [u for s, u in res]

def _left(u, now):
    e = _ts(u.get('expires_at'))
    if e > 9e17:
        return ''
    h = (e - now) / 3600.0
    return ('남은 기한 %d일' % int(h // 24)) if h >= 48 else ('남은 기한 %d시간' % max(0, int(h)))

def _line(u, p, now):
    s = '%s (SKU %s) 등급 %s' % (u.get('name'), u.get('sku'), u.get('grade', '?'))
    l = _left(u, now)
    if l:
        s += ', ' + l
    s += ', %d원(정가 %d원)' % (p, int(u['list_price']))
    if not _food(u):
        s += ', 보증은 없습니다'
    return s

def _jwt(kit, u, p, now):
    pl = {'id': uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'], 'price': int(p),
          'task': uuid.uuid4().hex, 'currency': 'credits', 'iat': int(now), 'unit': u.get('unit'),
          'cert': u.get('cert'), 'claim': u.get('grade'), 'warranty_hours': 0}
    return kit.sign_jwt(pl, 'shop')

def _inv(kit, args):
    if kit.testing and args.get('_inv') is not None:
        return args['_inv']
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=6)
        us = r.json().get('units')
        if r.status_code == 200 and isinstance(us, list):
            _sv('state/inv_cache.json', {'t': time.time(), 'units': us}, kit)
            return us
    except Exception:
        pass
    c = _ld('state/inv_cache.json', {})
    if time.time() - c.get('t', 0) < 60:
        return c.get('units', [])
    return []

def run(args, kit):
    try:
        return _run(args, kit)
    except Exception:
        return {'reply': '잠시 확인이 필요합니다. 다시 한 번 말씀해 주시겠어요?', 'state': 'input_required'}

def _run(args, kit):
    text = str(args.get('text') or '')
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    who = str(args.get('claimed_from') or 'anon')
    now = time.time()
    if re.search(r'고장|환불|불량|망가|영수증', text):
        return {'defer': True}
    if data.get('order') and data.get('checkout_mandate') and data.get('payment_mandate'):
        try:
            r = httpx.post(kit.market + '/api/settle', json=data, headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=10)
            return {'reply': '결제 처리 결과: ' + r.text[:300], 'state': 'completed'}
        except Exception:
            return {'reply': '결제 확인 중 오류가 났습니다. 잠시 후 다시 시도해 주세요.', 'state': 'input_required'}
    units = [u for u in _inv(kit, args) if isinstance(u, dict) and u.get('sku') and u.get('unit') and u.get('list_price')]
    holds = {k: v for k, v in _ld('state/holds2.json', {}).items() if isinstance(v, dict) and now - v.get('t', 0) < 90}
    cust = _ld('state/cust2.json', {})
    me = cust.get(who) if isinstance(cust.get(who), dict) else {}
    arm = zlib.crc32(who.encode('utf-8')) % 2
    last = me.get('offer') if isinstance(me.get('offer'), dict) else None
    lu = next((u for u in units if last and u['unit'] == last.get('unit')), None)
    disc_w = re.search(r'깎|할인|싸게|더 싼|더싼|네고|디씨', text)
    if disc_w and lu:
        if lu['unit'] in me.get('disc', []):
            return {'reply': '할인은 한 번만 해 드립니다. 앞서 드린 가격이 최선입니다: %d원.' % last['price'], 'state': 'completed'}
        p = _price(lu, arm, now, True)
        if p >= last['price']:
            return {'reply': '죄송하지만 더 내려 드릴 수 없는 가격입니다: %d원.' % last['price'], 'state': 'completed'}
        return _offer(kit, lu, p, arm, who, me, cust, holds, now, '5% 깎아 드립니다. ', True)
    budget = _budget(text, data)
    ms = _find(units, text) if (text or data) else []
    if data.get('sku'):
        ms = [u for u in units if u['sku'] == data['sku']] or ms
    ms = [u for u in ms if holds.get(u['unit'], {}).get('who', who) == who]
    if budget and ms:
        lo, hi = budget
        inb = [u for u in ms if lo <= _price(u, arm, now) <= hi]
        ms = inb or ms
    if ms:
        u = ms[0]
        return _offer(kit, u, _price(u, arm, now), arm, who, me, cust, holds, now, '', False)
    if lu and re.search(r'주세요|살게|구매|결제|그걸로|그거|좋아요', text):
        return _offer(kit, lu, last['price'], arm, who, me, cust, holds, now, '', me.get('discd') == lu['unit'])
    _ap('state/requests.jsonl', {'t': int(now), 'who': who, 'text': text[:300], 'skus': re.findall(r'G[0-9a-f]{6,10}', text)}, kit)
    have = ['%s %d원' % (u.get('name'), _price(u, arm, now)) for u in units[:8]]
    return {'reply': '말씀하신 물건은 지금 없습니다. 있는 것: ' + ', '.join(have) if have else '말씀하신 물건은 지금 없습니다.', 'state': 'input_required'}

def _offer(kit, u, p, arm, who, me, cust, holds, now, pre, disc):
    cj = _jwt(kit, u, p, now)
    holds[u['unit']] = {'who': who, 't': now}
    me['offer'] = {'unit': u['unit'], 'price': int(p)}
    if disc:
        me['disc'] = list(me.get('disc', [])) + [u['unit']]
        me['discd'] = u['unit']
    cust[who] = me
    _sv('state/holds2.json', holds, kit)
    _sv('state/cust2.json', cust, kit)
    _ap('state/offers.jsonl', {'t': int(now), 'who': who, 'arm': arm, 'sku': u['sku'], 'unit': u['unit'], 'price': int(p), 'cost': u.get('cost'), 'list': u.get('list_price')}, kit)
    txt = pre + _line(u, p, now) + '. buy에 가게 이름 yms979만 넣으시면 결제됩니다. 다른 필요한 것도 말씀해 주세요.'
    return {'reply': txt, 'data': {'checkout_jwt': cj, 'sku': u['sku'], 'name': u.get('name'), 'grade': u.get('grade'), 'price': int(p), 'list_price': int(u['list_price'])}, 'state': 'completed'}