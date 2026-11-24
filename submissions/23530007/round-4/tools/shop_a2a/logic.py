import json, os, re, time, uuid, math
import httpx

def _ld(p, d):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d

def _sv(p, o):
    os.makedirs('state', exist_ok=True)
    json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False)

def _exp(u):
    e = u.get('expires_at')
    if isinstance(e, (int, float)):
        return float(e)
    return 9e18 if not e else 9e18

def _price(u, first=True, disc=False):
    lp = int(u['list_price'])
    f = {'A': 1.0, 'B': 0.85, 'C': 0.70}.get(u.get('grade'), 0.7)
    p = int(lp * f)
    if disc:
        p = int(p * 0.9)
    p = max(p, math.ceil(float(u.get('cost', 0)) * 1.1))
    return max(1, min(p, lp))

def run(args, kit):
    now = int(time.time())
    who = str(args.get('claimed_from') or 'anon')
    text = str(args.get('text') or '')
    data = args.get('data') or {}
    if not isinstance(data, dict):
        data = {}
    try:
        hdr = {'authorization': 'Bearer ' + kit.token('shop')}
        if 'payment_mandate' in data:
            r = httpx.post(kit.market + '/api/settle', json=data['payment_mandate'], headers=hdr, timeout=6)
            return {'reply': '결제 처리 결과를 알려드려요: ' + r.text[:300], 'data': {'settle': r.text[:500]}, 'state': 'completed'}
        if kit.testing and args.get('_inv'):
            inv = args['_inv']
        else:
            inv = httpx.get(kit.market + '/api/inventory', headers=hdr, timeout=5).json()
        units = [u for u in inv.get('units', []) if u.get('grade') and u.get('grade') != 'expired']
        holds = _ld('state/holds.json', {})
        last = _ld('state/last.json', {})
        units = [u for u in units if not (holds.get(u['unit'], {}).get('until', 0) > now and holds[u['unit']].get('who') != who)]
        t = text
        if '말고' in t:
            t = t.split('말고', 1)[1]
        words = [w for w in re.split(r'[^0-9A-Za-z가-힣]+', t) if w]
        pieces = set()
        for w in words:
            for i in range(len(w)):
                for j in range(i + 2, len(w) + 1):
                    pieces.add(w[i:j])
        want = set()
        if data.get('sku'):
            want.add(str(data['sku']))
        for s in data.get('acceptable') or []:
            want.add(str(s))
        m = [u for u in units if u['sku'] in want] if want else []
        if not m and pieces:
            m = [u for u in units if any(p in u.get('name', '') for p in pieces)]
        if not m and not want and not pieces and who in last and last[who].get('sku'):
            m = [u for u in units if u['sku'] == last[who]['sku']]
        if not m:
            seen, items = set(), []
            for u in units:
                if u['sku'] not in seen and len(items) < 8:
                    seen.add(u['sku'])
                    items.append('%s(%s등급) %d원' % (u['name'], u['grade'], _price(u)))
            with open('state/requests.jsonl', 'a', encoding='utf-8') as f:
                f.write(json.dumps({'t': now, 'who': who, 'text': text[:200]}, ensure_ascii=False) + '\n')
            msg = '찾으시는 건 지금 없어요. 가진 것: ' + ', '.join(items) if items else '죄송해요, 지금 재고가 없어요.'
            return {'reply': msg, 'state': 'input_required'}
        m.sort(key=_exp)
        u = m[0]
        prev = last.get(who, {})
        ask = bool(re.search(r'깎|할인|싸게|네고|비싸|좀 더|디스카운트', text))
        disc = ask and prev.get('sku') == u['sku'] and not prev.get('disc')
        p = _price(u, True, disc)
        if data.get('budget') is not None:
            b = int(data['budget'])
            minp = math.ceil(float(u.get('cost', 0)) * 1.1)
            while p - p // 100 - 210 < minp:
                p += 1
            if p > b or p > int(u['list_price']):
                return {'reply': '예산 안에서는 원가 밑이라 어렵겠어요.', 'state': 'input_required'}
        payload = {'id': uuid.uuid4().hex, 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'], 'price': int(p), 'task': uuid.uuid4().hex, 'currency': 'credits', 'iat': now, 'unit': u['unit'], 'cert': u.get('cert'), 'claim': u['grade']}
        wh = 72 if (u['grade'] == 'A' and u.get('kind') != 'food' and u.get('category') != 'food') else 0
        payload['warranty_hours'] = wh
        jwt = kit.sign_jwt(payload, 'shop')
        holds[u['unit']] = {'who': who, 'until': now + 300}
        last[who] = {'sku': u['sku'], 'price': int(p), 'disc': bool(disc or prev.get('disc')), 't': now}
        _sv('state/holds.json', holds)
        _sv('state/last.json', last)
        with open('state/offers.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps({'t': now, 'unit': u['unit'], 'sku': u['sku'], 'price': int(p)}) + '\n')
        e = _exp(u)
        hl = ''
        if u.get('kind') == 'food' and e < 9e17:
            hl = ' 남은 시간 약 %d시간.' % max(0, int((e - now) / 3600))
        w = '보증 72시간 드려요.' if wh else '보증은 없어요.'
        r = '%s: %s등급.%s %s 가격은 %d원이에요. 사시려면 "buy"와 저희 가게 이름으로 말씀해 주세요.' % (u['name'], u['grade'], hl, w, p)
        return {'reply': r, 'data': {'checkout_jwt': jwt, 'sku': u['sku'], 'name': u['name'], 'grade': u['grade'], 'price': int(p)}, 'state': 'completed'}
    except Exception as ex:
        return {'reply': '죄송해요, 잠시 문제가 생겼어요. 조금 뒤에 다시 말씀해 주세요.', 'state': 'input_required', 'error': str(ex)[:100]}
