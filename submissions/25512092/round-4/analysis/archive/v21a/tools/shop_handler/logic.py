import json
import math
import time
import uuid
import httpx

YES = '살게 할게 그걸로 좋아요 살래 구매하겠 주문하겠 결제하겠 좋습니다'.split() + ['그거 주세요']
NO = ['비싸', '생각해', '다음에', '?']
STOP = ['안 살', '안살', '취소', '환불', '보류']
FRESH = '채소 야채 나물 계란 곡물 생수 김치 과일 생선 두부'.split()

def min_price(u, n):
    c = u['cost']
    h = ((u.get('expires_at') or 9e12) - n) / 3600
    return max(300, math.ceil(c * (.3 if h <= 6 else .6))) if h <= 24 else math.ceil((c * 1.1 + 210) / .99)

def hit(w, t):
    return len(w) > 1 and w[:2] in t and w[:2] not in '등급 재고 가격' and not w[0].isdigit()

def run(a, k):
    s = str(a.get('text') or '')
    ck = str(a.get('claimed_from') or '')
    fs = ['test_state.json', 'test_ledger.jsonl'] if k.testing else ['handler_state.json', 'ledger.jsonl']
    now = int(time.time())
    rec = {'ts': now, 'customer_key': ck, 'text': s[:300]}
    def log(**x):
        with open(fs[1], 'a', encoding='utf-8') as f:
            f.write(json.dumps(dict(rec, **x), ensure_ascii=False) + chr(10))
    if not ck or any(w in s for w in STOP):
        log(result='defer_stop')
        return {'defer': True}
    try:
        st = json.load(open(fs[0], encoding='utf-8'))
    except:
        st = {}
    rv = {x: v for x, v in (st.get('reserved') or {}).items() if v.get('until', 0) > now}
    if k.testing and '_inventory' in a:
        us = a['_inventory']
    else:
        us = httpx.get(k.market + '/api/inventory', headers={'authorization': 'Bearer ' + k.token('shop')}, timeout=15).json()['units']
    fr = []
    for u in us:
        h = ((u.get('expires_at') or 9e12) - now) / 3600
        if h > 0 and u.get('cost') and rv.get(u['unit'], {}).get('customer_key', ck) == ck:
            fr.append((h, u))
    of = st.setdefault('offers', {}).get(ck) or {}
    pk = None
    if now - of.get('ts', 0) <= 1800 and any(w in s for w in YES) and not any(w in s for w in NO):
        c = [x[1] for x in fr if x[1]['unit'] == of.get('unit')]
        if c:
            pk = (c[0], int(of['price']), '결제서를 보내요. 10분 안에 결제해 주세요.')
    if not pk:
        ex, sg, ws = [], [], []
        for w in s.replace('?', ',').replace('빼고', '말고').split():
            if '말고' in w:
                ex += sg + [w.split('말고')[0]]
                sg = []
            else:
                sg.append(w.strip(',.'))
                if w[-1] in ',.':
                    ws += sg
                    sg = []
        ws += sg
        rs = []
        for h, u in fr:
            t = f"{u['name']} {u.get('category')}"
            if any(hit(w, u['name']) for w in ex) or not any(hit(w, t) for w in ws):
                continue
            fl = min_price(u, now)
            p = 0 if h <= 24 else {'A': .8, 'B': .75}.get(u['grade'], 0) * (u.get('list_price') or 0) if any(w in t for w in FRESH) else fl * 1.05
            rs.append((h > 24, max(fl, round(p)), h, u))
        if not rs:
            log(result='defer_nomatch', ex=ex)
            return {'defer': True}
        _, pr, h, u = min(rs, key=lambda r: r[:2])
        wn = f'임박 특가, {round(h) or 1}시간 뒤 만료' if h <= 24 else f'소비기한 {round(h / 24)}일'
        ot = ', '.join([x for x in dict.fromkeys(r[3]['name'][:40] for r in rs) if x != u['name'][:40]][:3])
        sy = f"{u['grade'] or '?'}등급({wn}). 결제서를 함께 보내요. 다른 상품은 말씀해 주세요."
        sy += ot and f' 다른 상품: {ot}.'
        pk = (u, pr, sy)
    u, pr, sy = pk
    nm = u['name'][:40]
    rec.update(sku=u['sku'], name=nm)
    old = [v for v in rv.values() if v['customer_key'] == ck and v.get('sku') == u['sku'] and v.get('jwt')]
    if old:
        o = old[0]
        log(price=o['price'], result='checkout_reused')
        return {'reply': f"앞서 보낸 {nm} 결제서({o['price']:,}크레딧, {(o['until'] - now) // 60 + 1}분 유효)로 결제해 주세요.", 'data': {'checkout_jwt': o['jwt']}, 'state': 'input_required'}
    pl = {'id': str(uuid.uuid4()), 'shop': 'choo-chu', 'shop_url': k.shop_url, 'item': u['sku'], 'price': pr, 'task': str(uuid.uuid4()), 'currency': 'credits', 'iat': now, 'unit': u['unit'], 'claim': u['grade'] or ''}
    jwt = k.sign_jwt(pl, 'shop')
    st['reserved'] = {x: v for x, v in rv.items() if v['customer_key'] != ck}
    st['reserved'][u['unit']] = {'customer_key': ck, 'until': now + 600, 'sku': u['sku'], 'price': pr, 'jwt': jwt}
    st['offers'].pop(ck, None)
    with open(fs[0], 'w', encoding='utf-8') as f:
        json.dump(st, f, ensure_ascii=False)
    log(unit=u['unit'], price=pr, result='checkout_issued')
    return {'reply': f'{nm} {pr:,}크레딧, ' + sy, 'data': {'checkout_jwt': jwt}, 'state': 'input_required'}
