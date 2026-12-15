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

SYN = {'과일': ['사과', '배', '감귤', '귤', '바나나', '포도', '과일'], '채소': ['채소', '야채', '양파', '감자', '당근', '콩나물', '부추', '쌈'], '야채': ['채소', '야채', '양파', '감자', '당근', '콩나물', '부추', '쌈'],
       '간식': ['과자', '빵', '쿠키', '간식'], '반찬': ['김치', '반찬', '김'], '고기': ['고기', '삼겹', '닭', '소고기', '돼지'], '생선': ['생선', '고등어', '가자미'],
       '음료': ['음료', '주스', '생수', '콜라'], '생수': ['생수', '물'], '생필품': ['휴지', '세제', '샴푸', '비누'], '잡곡': ['쌀', '잡곡'], '쌀': ['쌀'], '라면': ['라면'],
       '국수': ['라면', '국수', '면'], '간편식': ['간편', '즉석', '죽', '밥'], '우유': ['우유', '두유'], '두유': ['우유', '두유'], '계란': ['계란', '달걀', '유정란'], '달걀': ['계란', '달걀', '유정란'], '김치': ['김치']}
JUNK = {'있나', '있어', '필요', '비슷', '하나', '이나', '예산', '정도', '이하', '이내', '가격', '종류', '신선', '고체', '기타', '식품', 'food', '제품'}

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
    res = []
    for u in units:
        sc = 0
        hay = str(u.get('name', '')) + ' ' + str(u.get('category', ''))
        for k in _keys(u):
            if k in text:
                sc += 2
        for w, vs in SYN.items():
            if w in text and any(v in hay for v in vs):
                sc += 1
        if sc:
            res.append((sc, u))
    szs = re.findall(r'\d+(?:\.\d+)?\s*(?:kg|L|ml|g)', text, re.I)
    if szs and res:
        r2 = [(s, u) for s, u in res if any(z.replace(' ', '').lower() in str(u.get('name', '')).replace(' ', '').lower() for z in szs)]
        res = r2 or res
    res.sort(key=lambda x: (-x[0], _exp(x[1])))
    return [u for s, u in res]

def _left(u, now):
    e = _exp(u)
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
          'task': 'co-' + uuid.uuid4().hex[:12], 'currency': 'credits', 'iat': now, 'unit': u['unit'], 'cert': u.get('cert'),
          'claim': u.get('grade'), 'warranty_hours': 0}
    return kit.sign_jwt(pl, 'shop')

def _inv(kit, now):
    try:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=8)
        j = r.json()
        us = j.get('units')
        if r.status_code == 200 and isinstance(us, list):
            _sv('state/inv.json', {'t': now, 'units': us}, kit)
            return us
    except Exception:
        pass
    c = _ld('state/inv.json', {})
    try:
        if now - float(c.get('t', 0)) < 60:
            return [u for u in c.get('units', []) if isinstance(u, dict)]
    except Exception:
        pass
    return []

def _holds(now):
    out = {}
    raw = _ld('state/holds.json', {})
    for k, v in raw.items():
        try:
            if isinstance(v, dict) and now - float(v.get('t', v.get('until', 0) - 90 if 'until' in v else 0)) < 90:
                out[k] = {'w': v.get('w', v.get('who', '')), 't': float(v.get('t', v.get('until', 0) - 90))}
        except Exception:
            continue
    return out

def run(args, kit):
    now = int(time.time())
    text = str(args.get('text') or '')
    data = args.get('data') if isinstance(args.get('data'), dict) else {}
    who = str(args.get('claimed_from') or 'anon')
    try:
        if data.get('order') and data.get('checkout_mandate') and data.get('payment_mandate'):
            r = httpx.post(kit.market + '/api/settle', json=data, headers={'authorization': 'Bearer ' + kit.token('shop')}, timeout=12)
            return {'reply': '결제 처리 결과: ' + r.text[:300], 'state': 'completed'}
        if re.search(r'고장|환불|불량|망가|영수증', text):
            return {'defer': True}
        units = _inv(kit, now)
        if not units:
            return {'reply': '재고를 확인하는 데 잠시 걸립니다. 조금 뒤 다시 말씀해 주세요.', 'state': 'input_required'}
        arm = zlib.crc32(who.encode()) % 2
        mk = _ld('state/market.json', {})
        holds = _holds(now)
        cust = _ld('state/cust.json', {})
        cu = cust.get(who) if isinstance(cust.get(who), dict) else {}
        disc_units = cu.get('disc') if isinstance(cu.get('disc'), list) else []
        avail = [u for u in units if isinstance(u, dict) and u.get('unit') and u.get('sku') and 'list_price' in u
                 and (holds.get(u['unit'], {}).get('w') in (None, who))]
        wantdisc = bool(re.search(r'깎|할인|싸게|더 싼|에누리|네고', text))
        again = bool(re.search(r'그걸로|그거|주세요|살게', text))
        chosen = None
        lastu = cu.get('last') if isinstance(cu.get('last'), str) else None
        matches = _find(avail, text)
        if (wantdisc or again) and lastu and not matches:
            chosen = next((u for u in avail if u['unit'] == lastu), None)
        bd = _budget(text, data)
        if matches and not chosen:
            if bd:
                inb = [u for u in matches if bd[0] <= _price(u, arm, now, mk) <= bd[1]]
                matches = inb or matches
            chosen = matches[0]
        if not chosen:
            lst = ', '.join('%s %d원' % (u.get('name'), _price(u, arm, now, mk)) for u in avail[:8])
            _ap('state/requests.jsonl', {'t': now, 'who': who, 'text': text[:300], 'skus': re.findall(r'G[0-9a-f]{6,10}', text)}, kit)
            return {'reply': '말씀하신 물건은 지금 없습니다. 있는 것: ' + (lst or '없음'), 'state': 'input_required'}
        d = wantdisc and chosen['unit'] not in disc_units
        p = _price(chosen, arm, now, mk, d)
        if d:
            disc_units.append(chosen['unit'])
        holds[chosen['unit']] = {'w': who, 't': now}
        cust[who] = {'last': chosen['unit'], 'disc': disc_units, 'arm': arm}
        _sv('state/holds.json', holds, kit)
        _sv('state/cust.json', cust, kit)
        _ap('state/offers.jsonl', {'t': now, 'who': who, 'arm': arm, 'sku': chosen['sku'], 'unit': chosen['unit'], 'price': p, 'cost': chosen.get('cost'), 'list': chosen.get('list_price')}, kit)
        txt = _line(chosen, p, now)
        if wantdisc and not d:
            txt = '이미 한 번 깎아 드렸습니다. ' + txt
        others = [u for u in matches[1:3] if u['unit'] != chosen['unit']] if matches else []
        if others:
            txt += ' / 다른 것: ' + ', '.join('%s %d원' % (u.get('name'), _price(u, arm, now, mk)) for u in others) + ' (원하시면 말씀하세요)'
        txt += ' buy에 가게 이름 %s만 넣으시면 결제됩니다.' % kit.name
        return {'reply': txt, 'data': {'checkout_jwt': _jwt(kit, chosen, p, now), 'sku': chosen['sku'], 'name': chosen.get('name'), 'grade': chosen.get('grade'), 'price': p, 'list_price': chosen['list_price']}, 'state': 'completed'}
    except Exception:
        return {'reply': '잠시 확인이 필요합니다. 한 번 더 말씀해 주세요.', 'state': 'input_required'}