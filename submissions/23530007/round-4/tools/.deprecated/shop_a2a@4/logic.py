import json, os, re, time, uuid, zlib
from datetime import datetime
import httpx

def _ld(p, d):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d

def _sv(p, o, kit):
    if kit.testing:
        return
    os.makedirs('state', exist_ok=True)
    t = p + '.tmp'
    json.dump(o, open(t, 'w', encoding='utf-8'), ensure_ascii=False)
    os.replace(t, p)

def _ap(p, o, kit):
    if kit.testing:
        return
    os.makedirs('state', exist_ok=True)
    with open(p, 'a', encoding='utf-8') as f:
        f.write(json.dumps(o, ensure_ascii=False) + '\n')

def _exp(u):
    e = u.get('expires_at')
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

def _mp(sku, mk):
    try:
        v = mk.get(sku) if isinstance(mk, dict) else None
        if isinstance(v, dict):
            v = v.get('price')
        return float(v) if v else None
    except Exception:
        return None

def _price(u, arm, now, mk, disc=False):
    lp = int(u['list_price'])
    e = _exp(u)
    left = (e - now) / 86400.0
    if _food(u) and e < 9e17:
        m = 0.84 if left >= 14 else (0.72 if left >= 5 else 0.60)
        if left * 24 < 6:
            m = 0.5
    else:
        m = {'A': 0.84, 'B': 0.72}.get(u.get('grade'), 0.60)
    if arm:
        m -= 0.08
    p = int(round(lp * m / 10.0)) * 10
    q = _mp(u['sku'], mk)
    if q:
        p = min(p, int(q * 1.03 // 10 * 10))
    if disc:
        p = int(round(p * 0.95 / 10.0)) * 10
    p = max(p, _floor(float(u.get('cost', 0))))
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

SYN = {'과일': ['사과', '배', '감귤', '귤', '바나나', '포도', '과일'], '채소': ['채소', '야채', '양파', '감자', '당근', '콩나물', '부추', '쌈'], '야채': ['채소', '야채', '양파', '감자', '당근', '콩나물', '부추', '쌈'],
       '간식': ['과자', '빵', '쿠키', '간식'], '반찬': ['김치', '반찬', '김'], '고기': ['고기', '삼겹', '닭', '소고기', '돼지'], '생선': ['생선', '고등어', '가자미'],
       '음료': ['음료', '주스', '생수', '콜라'], '생수': ['생수', '물'], '생필품': ['휴지', '세제', '샴푸', '비누'], '잡곡': ['쌀', '잡곡'], '쌀': ['쌀'], '라면': ['라면'],
       '국수': ['라면', '국수', '면'], '간편식': ['간편', '즉석', '죽', '밥'], '우유': ['우유', '두유'], '두유': ['우유', '두유'], '계란': ['계란', '달걀', '유정란'], '달걀': ['계란', '달걀', '유정란'], '김치': ['김치']}
JUNK = {'있나', '있어', '필요', '비슷', '하나', '이나', '예산', '정도', '이하', '이내', '가격', '종류', '신선', '고체', '기타', '식품', 'food', '제품'}

def _keys(u):
    ks = set()
    for part in re.split(r'[^0-9A-Za-z가-힣]+', u.get('name', '') + ' ' + str(u.get('category', ''))):
        if len(part) >= 2 and not re.search(r'\d', part) and part not in JUNK:
            ks.add(part)
    return ks

def _find(units, text):
    res = []
    sk = set(re.findall(r'G[0-9a-f]{6,10}', text))
    if sk:
        res = [u for u in units if u['sku'] in sk]
        if res:
            return res, 'sku'
    tx = text
    for u in units:
        sc = 0
        hay = u.get('name', '') + ' ' + str(u.get('category', ''))
        for k in _keys(u):
            if k in tx:
                sc += 2
        for w, vs in SYN.items():
            if w in tx and any(v in hay for v in vs):
                sc += 1
        if sc:
            res.append((sc, u))
    szs = re.findall(r'\d+(?:\.\d+)?\s*(?:kg|L|ml|g)', text, re.I)
    if szs and res:
        r2 = [(s, u) for s, u in res if any(z.replace(' ', '').lower() in u.get('name', '').replace(' ', '').lower() for z in szs)]
        res = r2 or res
    res.sort(key=lambda x: (-x[0], _exp(x[1])))
    return [u for s, u in res], 'kw'

def _left(u, now):
    e = _exp(u)
    if e > 9e17:
        return ''
    h = (e - now) / 3600.0
    return ('남은 기한 %d일' % int(h // 24)) if h >= 48 else ('남은 기한 %d시간' % max(0, int(h)))

def _line(u, p, now):
    s = '%s (SKU %s) 등급 %s' % (u['name'], u['sku'], u.get('grade', '?'))
    l = _left(u, now)
    if l:
        s += ', ' + l
    s += ', %d원(정가 %d원)' % (p, int(u['list_price']))
    if not _food(u):
        s += ', 보증은 없습니다'
    return s

def _jwt(kit, u, p, now):
    pl = {'id': uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'], 'price': int(p),
          'task': 'co-' + uuid.uuid4().hex[:12], 'currency': 'credits', 'iat': now, 'unit': u['unit'], 'cert': u.get('cert'),
          'claim': u.get('grade'), 'warranty_hours': 0}
    return kit.sign_jwt(pl, 'shop')

def run(args, kit):
    now = int(time.time())
    who = str(args.get('claimed_from') or 'anon')
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict):
        data = {}
    if re.search(r'고장|환불|불량|망가|깨졌|터졌|상했|영수증', text) and not data.get('payment_mandate'):
        return {'defer': True}
    hdr = {'authorization': 'Bearer ' + kit.token('shop')}
    try:
        if 'payment_mandate' in data and 'order' in data:
            r = httpx.post(kit.market + '/api/settle', json=data, headers=hdr, timeout=10)
            return {'reply': '결제 처리 결과: ' + r.text[:300], 'state': 'completed'}
        units = None
        try:
            r = httpx.get(kit.market + '/api/inventory', headers=hdr, timeout=6)
            units = r.json().get('units') or []
            _sv('state/inv.json', {'t': now, 'units': units}, kit)
        except Exception:
            c = _ld('state/inv.json', {})
            if now - c.get('t', 0) < 60:
                units = c.get('units')
        if units is None:
            return {'reply': '잠시 재고를 확인하지 못했습니다. 곧 다시 말씀해 주세요.', 'state': 'input_required'}
        units = [u for u in units if u.get('unit') and u.get('list_price')]
        mk = _ld('state/market.json', {})
        holds = _ld('state/holds.json', {})
        holds = {k: v for k, v in holds.items() if now - v['t'] < 90}
        cust = _ld('state/cust.json', {})
        me = cust.get(who, {'offers': {}, 'disc': {}})
        arm = zlib.crc32(who.encode()) % 2
        res, mode = _find(units, text)
        if not res and me.get('unit'):
            res = [u for u in units if u['unit'] == me['unit']]
        bd = _budget(text, data)
        wantdisc = bool(re.search(r'깎|할인|싸게|더 싼|싼 건|에누리', text))
        if res and bd:
            inb = [u for u in res if bd[0] <= _price(u, arm, now, mk) <= bd[1]]
            res = inb or res
        if not res:
            _ap('state/requests.jsonl', {'t': now, 'who': who, 'text': text[:300], 'skus': re.findall(r'G[0-9a-f]{6,10}', text)}, kit)
            have = []
            seen = set()
            for u in sorted(units, key=_exp):
                if u['sku'] in seen:
                    continue
                seen.add(u['sku'])
                have.append('%s %d원' % (u['name'], _price(u, arm, now, mk)))
            return {'reply': '말씀하신 건 지금 없습니다. 있는 것: ' + ', '.join(have[:8]) if have else '말씀하신 건 지금 없습니다.', 'state': 'input_required'}
        # one unit per sku, free of other customers' holds
        free, heldn, seen = [], 0, set()
        for u in res:
            h = holds.get(u['unit'])
            if h and h['who'] != who:
                heldn += 1
                continue
            if u['sku'] in seen:
                continue
            seen.add(u['sku'])
            free.append(u)
        if not free:
            return {'reply': '잠깐 다른 손님께 권해 드린 중입니다. 1분 뒤 다시 말씀해 주세요.', 'state': 'input_required'}
        free = free[:5]
        lines, first, fp = [], None, None
        for u in free:
            if u['unit'] in me['offers'] and not (wantdisc and u['unit'] not in me['disc']):
                p = me['offers'][u['unit']]
            elif wantdisc and u['unit'] not in me['disc'] and u['unit'] in me['offers']:
                p = _price(u, arm, now, mk, True)
                p = min(p, me['offers'][u['unit']])
                me['disc'][u['unit']] = 1
            else:
                p = _price(u, arm, now, mk)
            me['offers'][u['unit']] = p
            lines.append(_line(u, p, now))
            if first is None:
                first, fp = u, p
        holds[first['unit']] = {'who': who, 't': now}
        me['unit'] = first['unit']
        cust[who] = me
        _sv('state/holds.json', holds, kit)
        _sv('state/cust.json', cust, kit)
        _ap('state/offers.jsonl', {'t': now, 'who': who, 'arm': arm, 'sku': first['sku'], 'unit': first['unit'], 'price': fp, 'cost': first.get('cost'), 'list': first['list_price']}, kit)
        head = '안녕하세요, yms979입니다. ' + ('같은 종류로 이것이 있습니다: ' if mode == 'kw' and len(free) > 1 else '')
        txt = head + ' / '.join(lines)
        if len(free) > 1:
            txt += '. 첫 번째 상품 기준으로 결제 준비해 드립니다.'
        txt += ' buy에 가게 이름 yms979만 넣으시면 결제됩니다.'
        d = {'checkout_jwt': _jwt(kit, first, fp, now), 'sku': first['sku'], 'name': first['name'], 'grade': first.get('grade'), 'price': fp, 'list_price': int(first['list_price'])}
        return {'reply': txt, 'data': d, 'state': 'completed'}
    except Exception as e:
        return {'reply': '잠시 확인이 늦어졌습니다. 다시 한 번 말씀해 주세요.', 'state': 'input_required'}