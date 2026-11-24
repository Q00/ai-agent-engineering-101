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

def _isfood(u):
    return u.get('kind') == 'food' or u.get('category') == 'food'

def _floor(cost):
    p = int(cost * 1.08)
    while p - p // 100 - 210 < cost * 1.08:
        p += 1
    return p

def _mp(sku, mk):
    try:
        if isinstance(mk, dict):
            v = mk.get(sku)
            if isinstance(v, dict):
                v = v.get('price')
            return float(v) if v else None
        if isinstance(mk, list):
            for r in mk:
                if r.get('sku') == sku and r.get('price'):
                    return float(r['price'])
    except Exception:
        pass
    return None

def _price(u, arm, now, mk, disc=False):
    lp = int(u['list_price'])
    e = _exp(u)
    left = (e - now) / 86400.0
    if _isfood(u) and e < 9e17:
        m = 0.84 if left >= 14 else (0.72 if left >= 5 else 0.60)
        if left * 24 < 6:
            m = 0.5
    else:
        m = {'A': 0.84, 'B': 0.72}.get(u.get('grade'), 0.60)
    if arm:
        m -= 0.08
    p = int(round(lp * m / 10.0)) * 10
    fl = _floor(float(u.get('cost', 0)))
    q = _mp(u['sku'], mk)
    if q:
        p = min(p, int(q * 1.03 // 10 * 10))
    if disc:
        p = int(round(p * 0.95 / 10.0)) * 10
    p = max(p, fl)
    return max(1, min(p, lp))

BRE = r'\d[\d.,]*\s*(?:만\s*\d*\s*천?|천|만)?\s*원\S*'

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
    n = float(m.group(1))
    u = m.group(2)
    v = int(n * (10000 if u == '만' else 1000 if u == '천' else 1))
    s = m.group(3)
    if s == '대':
        return v, v + (9999 if u == '만' else 999)
    if s in ('쯤', '정도'):
        return 0, int(v * 1.1)
    return 0, v

ONE = set('쌀콩김빵떡물귤배감밤무파꿀잼햄차죽면밥탕국')
STOP = {'있나', '있어', '있나요', '주세요', '필요', '있어요', '비슷', '비슷한', '하나', '싶어', '싶어요', '이나', '예산', '정도', '이하', '이내', '안쪽', '그걸로', '그거', '깎아', '할인', '혹시', '찾아요', '찾고', '사고', '살게', '싶은데', '있을까요', '있을까', '말고', '같은', '종류', '가격', '영수증', '알려주세요', '파시는'}
PART = ['으로', '하고', '이나', '에서', '까지', '은', '는', '이', '가', '을', '를', '도', '랑', '과', '와', '요', '의', '로', '만']
SYN = {'과일': ['사과', '배', '귤', '바나나', '과일', '포도', '감'], '간식': ['과자', '빵', '간식', '쿠키'], '반찬': ['김치', '반찬', '김'], '고기': ['고기', '삼겹', '닭', '소고기', '돼지'], '음료': ['음료', '주스', '생수', '콜라', '차'], '생필품': ['휴지', '세제', '샴푸', '비누'], '잡곡': ['쌀', '잡곡'], '국수': ['라면', '국수', '면'], '간편식': ['간편', '즉석', '죽', '밥']}

def _words(text):
    t = text.split('말고', 1)[-1]
    t = re.sub(BRE, ' ', t)
    out = []
    for w in re.split(r'[^0-9A-Za-z가-힣]+', t):
        if not w or re.search(r'[0-9A-Za-z]', w):
            continue
        if w in STOP:
            continue
        for p in PART:
            if w.endswith(p) and len(w) > len(p):
                w = w[:-len(p)]
                break
        if w in STOP:
            continue
        if len(w) == 1 and w not in ONE:
            continue
        out.append(w)
    return out

def _find(units, text):
    ws = _words(text)
    keys = []
    for w in ws:
        ks = {w}
        for k, vs in SYN.items():
            if k in w:
                ks |= set(vs)
        keys.append(ks)
    res = []
    for u in units:
        hay = u.get('name', '') + ' ' + str(u.get('category', ''))
        sc = sum(1 for ks in keys if any(k in hay for k in ks))
        if sc:
            res.append((sc, u))
    szs = re.findall(r'\d+(?:\.\d+)?\s*(?:kg|L|ml|g)', text, re.I)
    if szs and res:
        r2 = [(s, u) for s, u in res if any(z.replace(' ', '').lower() in u.get('name', '').replace(' ', '').lower() for z in szs)]
        res = r2 or res
    return res, bool(ws)

def run(args, kit):
    now = int(time.time())
    who = str(args.get('claimed_from') or 'anon')
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict):
        data = {}
    if re.search(r'고장|환불|불량|망가|깨졌|터졌|상했', text):
        return {'defer': True}
    try:
        hdr = {'authorization': 'Bearer ' + kit.token('shop')}
        if 'payment_mandate' in data and 'order' in data:
            r = httpx.post(kit.market + '/api/settle', json=data, headers=hdr, timeout=8)
            return {'reply': '결제 처리 결과입니다: ' + r.text[:300], 'data': {'settle': r.text[:500]}, 'state': 'completed'}
        inv = None
        try:
            if kit.testing and args.get('_inv'):
                inv = args['_inv']
            else:
                inv = httpx.get(kit.market + '/api/inventory', headers=hdr, timeout=5).json()
                _sv('state/inv.json', {'t': now, 'inv': inv}, kit)
        except Exception:
            c = _ld('state/inv.json', {})
            if now - c.get('t', 0) < 60:
                inv = c.get('inv')
        if not inv:
            return {'reply': '잠시 확인이 늦어지고 있어요. 곧 다시 말씀해 주세요.', 'state': 'input_required'}
        mk = _ld('state/market.json', {})
        holds = _ld('state/holds.json', {})
        last = _ld('state/last.json', {})
        units = [u for u in inv.get('units', []) if u.get('grade') and u.get('grade') != 'expired' and _exp(u) > now + 3600
                 and _floor(float(u.get('cost', 0))) <= int(u['list_price'])]
        units = [u for u in units if not (holds.get(u['unit'], {}).get('until', 0) > now and holds[u['unit']].get('who') != who)]
        arm = zlib.crc32(who.encode()) % 2
        want = set()
        if data.get('sku'):
            want.add(str(data['sku']))
        for s in data.get('acceptable') or []:
            want.add(str(s))
        want |= set(re.findall(r'SKU\s*([A-Za-z0-9]+)', text))
        want |= set(re.findall(r'\b[GF][0-9a-f]{8}\b', text))
        bud = _budget(text, data)
        prev = last.get(who, {})
        ask = bool(re.search(r'깎|할인|싸게|네고|더 싼|비싸', text))
        buy = bool(re.search(r'그걸로|그거|살게|주세요', text))
        sc = {}
        m = [u for u in units if u['sku'] in want] if want else []
        for u in m:
            sc[u['unit']] = 9
        if not m:
            res, hasw = _find(units, text)
            m = [u for _, u in res]
            for s, u in res:
                sc[u['unit']] = s
            if not m and not hasw and prev.get('sku') and (ask or buy):
                m = [u for u in units if u['sku'] == prev['sku']]
            if not m and not hasw and bud:
                m = list(units)
        disc = False
        if m and ask and prev.get('sku') == m[0]['sku'] and prev.get('sku'):
            if prev.get('disc'):
                m = [u for u in m if u['unit'] == prev.get('unit')] or m
            else:
                disc = True
        if not m:
            seen, items = set(), []
            for u in sorted(units, key=lambda x: _exp(x)):
                if u['sku'] not in seen and len(items) < 8:
                    seen.add(u['sku'])
                    items.append('%s(%s등급) %d원' % (u['name'], u['grade'], _price(u, arm, now, mk)))
            _ap('state/requests.jsonl', {'t': now, 'who': who, 'text': text[:200], 'skus': sorted(want)}, kit)
            return {'reply': '말씀하신 물건은 지금 없습니다. ' + ('지금 있는 것: ' + ', '.join(items) if items else '재고를 다시 채우는 중이에요.'), 'state': 'input_required'}
        def key(u):
            p = _price(u, arm, now, mk)
            inb = 0
            if bud:
                inb = 0 if bud[0] <= p <= bud[1] else 1
            return (-sc.get(u['unit'], 0), inb, p if (bud and inb) else 0, _exp(u))
        m.sort(key=key)
        u = m[0]
        pd = prev.get('disc') or (disc and u['sku'] == prev.get('sku'))
        p = _price(u, arm, now, mk, disc)
        payload = {'id': uuid.uuid4().hex[:12], 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'], 'price': int(p),
                   'task': 't' + uuid.uuid4().hex, 'currency': 'credits', 'iat': now, 'unit': u['unit'],
                   'cert': u.get('cert'), 'claim': u['grade'], 'warranty_hours': 0}
        jwt = kit.sign_jwt(payload, 'shop')
        holds[u['unit']] = {'who': who, 'until': now + 300}
        holds = {k: v for k, v in holds.items() if v.get('until', 0) > now}
        last[who] = {'sku': u['sku'], 'unit': u['unit'], 'price': int(p), 'disc': bool(pd), 't': now}
        _sv('state/holds.json', holds, kit)
        _sv('state/last.json', last, kit)
        _ap('state/offers.jsonl', {'t': now, 'who': who, 'arm': arm, 'sku': u['sku'], 'unit': u['unit'], 'price': int(p), 'cost': u.get('cost'), 'list': u['list_price']}, kit)
        e = _exp(u)
        if _isfood(u) and e < 9e17:
            hl = (e - now) / 3600.0
            lf = '남은 기한 %d일' % int(hl // 24) if hl >= 48 else '남은 기한 %d시간' % int(hl)
        else:
            lf = '보증은 없습니다'
        txt = '%s, %s등급, %s, %d원(정가 %d원)입니다.' % (u['name'], u['grade'], lf, p, u['list_price'])
        if bud and p > bud[1]:
            txt += ' 말씀하신 예산보다 높지만 가장 맞는 것이 이 가격이에요.'
        if disc:
            txt += ' 5% 깎아 드렸어요.'
        elif ask and prev.get('disc'):
            txt += ' 깎아 드린 가격이 마지막이에요.'
        oth, seen = [], {u['sku']}
        for x in m[1:]:
            if x['sku'] not in seen and len(oth) < 3 and sc.get(x['unit'], 0) >= sc.get(u['unit'], 0):
                seen.add(x['sku'])
                oth.append('%s %d원' % (x['name'], _price(x, arm, now, mk)))
        if oth:
            txt += ' 다른 것: ' + ', '.join(oth) + '(원하시면 말씀하세요).'
        txt += ' buy에 가게 이름 %s만 넣으시면 결제됩니다.' % kit.name
        return {'reply': txt, 'data': {'checkout_jwt': jwt, 'sku': u['sku'], 'name': u['name'], 'grade': u['grade'], 'price': int(p), 'list_price': u['list_price']}, 'state': 'completed'}
    except Exception as ex:
        return {'reply': '잠시 확인이 늦어지고 있어요. 다시 한 번 말씀해 주세요.', 'state': 'input_required'}