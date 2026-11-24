import json, os, re, time, uuid, math, zlib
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

def _price(u, arm, now, disc=False):
    lp = int(u['list_price'])
    g = u.get('grade')
    e = _exp(u)
    left = (e - now) / 86400.0
    if _isfood(u) and e < 9e17:
        m = 0.90 if left >= 14 else (0.78 if left >= 5 else 0.65)
        if left * 24 < 6:
            m = 0.5
    else:
        m = {'A': 0.90, 'B': 0.78}.get(g, 0.65)
    if arm:
        m -= 0.08
    p = int(round(lp * m / 10.0)) * 10
    fl = _floor(float(u.get('cost', 0)))
    if disc:
        p = max(int(round(p * 0.95 / 10.0)) * 10, fl)
    p = max(p, fl)
    return max(1, min(p, lp))

def run(args, kit):
    now = int(time.time())
    who = str(args.get('claimed_from') or 'anon')
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict):
        data = {}
    if re.search(r'고장|환불|불량|망가|영수증|깨졌|터졌|상했', text):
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
        units = [u for u in inv.get('units', []) if u.get('grade') and u.get('grade') != 'expired' and _exp(u) > now + 3600]
        holds = _ld('state/holds.json', {})
        last = _ld('state/last.json', {})
        units = [u for u in units if not (holds.get(u['unit'], {}).get('until', 0) > now and holds[u['unit']].get('who') != who)]
        arm = zlib.crc32(who.encode()) % 2
        want = set()
        if data.get('sku'):
            want.add(str(data['sku']))
        for s in data.get('acceptable') or []:
            want.add(str(s))
        want |= set(re.findall(r'SKU\s*([A-Za-z0-9]+)', text))
        want |= set(re.findall(r'\bG[0-9a-f]{8}\b|\bF[0-9a-f]{8}\b', text))
        m = [u for u in units if u['sku'] in want] if want else []
        ask = bool(re.search(r'깎|할인|싸게|네고|더 싼|비싸', text))
        prev = last.get(who, {})
        if not m and ask and prev.get('sku'):
            m = [u for u in units if u['sku'] == prev['sku']]
        if not m:
            syn = {'과일': ['사과', '배', '귤', '바나나', '과일'], '간식': ['과자', '빵', '간식'], '반찬': ['김치', '반찬'], '고기': ['고기', '삼겹', '닭', '소고기', '돼지'], '음료': ['음료', '주스', '생수', '콜라'], '생필품': ['휴지', '세제', '샴푸', '비누'], '쌀': ['쌀', '잡곡'], '라면': ['라면', '국수', '면']}
            t = text.split('말고', 1)[-1]
            words = [w for w in re.split(r'[^0-9A-Za-z가-힣]+', t) if len(w) >= 1]
            keys = set()
            for w in words:
                for k, vs in syn.items():
                    if k in w:
                        keys |= set(vs)
                for i in range(len(w)):
                    for j in range(i + 2, len(w) + 1):
                        keys.add(w[i:j])
            stop = {'있나', '있나요', '주세요', '필요', '있어요', '비슷', '비슷한', '하나', '싶어', '싶어요'}
            keys = {k for k in keys if k not in stop}
            szs = re.findall(r'\d+(?:\.\d+)?\s*(?:kg|L|ml|g)', text, re.I)
            m = [u for u in units if any(k in (u.get('name', '') + u.get('category', '')) for k in keys)]
            if szs and m:
                m2 = [u for u in m if any(s.replace(' ', '').lower() in u.get('name', '').replace(' ', '').lower() for s in szs)]
                m = m2 or m
        if not m:
            seen, items = set(), []
            for u in units:
                if u['sku'] not in seen and len(items) < 8:
                    seen.add(u['sku'])
                    items.append('%s(%s등급) %d원' % (u['name'], u['grade'], _price(u, arm, now)))
            _ap('state/requests.jsonl', {'t': now, 'who': who, 'text': text[:200], 'skus': sorted(want)}, kit)
            msg = '말씀하신 건 지금 없습니다. 있는 것: ' + ', '.join(items) if items else '죄송합니다, 지금 재고가 없습니다.'
            return {'reply': msg, 'state': 'input_required'}
        budget = data.get('budget')
        mb = re.search(r'(\d+)\s*만\s*원\s*(이하|이내|아래)', text)
        if budget is None and mb:
            budget = int(mb.group(1)) * 10000
        m.sort(key=lambda u: (budget is not None and _price(u, arm, now) > int(budget), _exp(u)))
        u = m[0]
        given = last.get(who, {}).get('discs', [])
        disc = ask and prev.get('sku') == u['sku'] and u['sku'] not in given
        p = _price(u, arm, now, disc)
        if budget is not None and p > int(budget):
            return {'reply': '예산 안에서는 밑지는 값이라 어렵습니다. 가장 낮은 값은 %d원입니다.' % p, 'state': 'input_required'}
        payload = {'id': uuid.uuid4().hex, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'], 'price': int(p), 'task': uuid.uuid4().hex, 'currency': 'credits', 'iat': now, 'unit': u['unit'], 'cert': u.get('cert'), 'claim': u['grade'], 'warranty_hours': 0}
        jwt = kit.sign_jwt(payload, 'shop')
        holds[u['unit']] = {'who': who, 'until': now + 300}
        discs = list(given) + ([u['sku']] if disc else [])
        last[who] = {'sku': u['sku'], 'price': int(p), 'discs': discs, 't': now}
        _sv('state/holds.json', holds, kit)
        _sv('state/last.json', last, kit)
        _ap('state/offers.jsonl', {'t': now, 'who': who, 'arm': arm, 'sku': u['sku'], 'unit': u['unit'], 'price': int(p), 'cost': u.get('cost'), 'list': u.get('list_price')}, kit)
        e = _exp(u)
        hl = ''
        if _isfood(u) and e < 9e17:
            h = max(0, int((e - now) / 3600))
            hl = ' 남은 기한 %d일 %d시간.' % (h // 24, h % 24) if h >= 24 else ' 남은 기한 %d시간.' % h
        w = '' if _isfood(u) else ' 보증은 없습니다.'
        r = '%s: %s등급.%s%s 가격 %d원(정가 %d원). 사시려면 buy에 가게 이름 %s만 넣으시면 결제됩니다.' % (u['name'], u['grade'], hl, w, p, int(u['list_price']), kit.name)
        return {'reply': r, 'data': {'checkout_jwt': jwt, 'sku': u['sku'], 'name': u['name'], 'grade': u['grade'], 'price': int(p), 'list_price': int(u['list_price'])}, 'state': 'completed'}
    except Exception as ex:
        return {'reply': '죄송합니다, 잠시 문제가 생겼어요. 조금 뒤에 다시 말씀해 주세요.', 'state': 'input_required', 'error': str(ex)[:100]}