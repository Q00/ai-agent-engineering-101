import time, math, json, hashlib, re, os
from pathlib import Path
import httpx

def integer(x):
    if isinstance(x, bool) or not isinstance(x, (int, str)) or not str(x).isascii() or not str(x).isdigit():
        raise ValueError()
    return int(x)

def dt(x):
    if isinstance(x, float) and math.isfinite(x) and x >= 0:
        return math.floor(x)
    return integer(x)

def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()

def rej(s):
    return {'state': 'rejected', 'reply': s}

def run(a, kit):
    lock = None
    try:
        d = a.get('data') or {}; text = a.get('text') or ''
        if not isinstance(d, dict) or not isinstance(text, str): return rej('주문 형식이 올바르지 않습니다.')
        sku = d.get('sku') or ((re.search(r'\\bG[0-9a-fA-F]{8}\\b', text) or [None])[0])
        grade = str(d.get('grade') or '').upper()
        if not grade:
            m = re.search(r'(?:grade\\s*|\\b)([ABC])(?:\\s*등급)?\\b', text, re.I); grade = m.group(1).upper() if m else ''
        if not isinstance(sku, str) or not sku or grade not in ('A','B','C'): return rej('SKU와 등급을 정확히 알려 주세요.')
        if integer(d.get('qty', d.get('quantity', 1))) != 1: return rej('한 번에 1개만 주문할 수 있습니다.')
        unit = d.get('unit', d.get('unit_id'))
        offers = []
        for k in ('price','offer','offered_price'):
            if k in d: offers.append(integer(d[k]))
        if offers and len(set(offers)) != 1: return rej('제시 가격이 서로 다릅니다.')
        h = {'Authorization': 'Bearer ' + kit.token('shop')}
        ch = httpx.get(kit.market + '/api/chain', headers=h, timeout=15); ch.raise_for_status(); chain = ch.json()
        bps = integer(chain['market_fee_bps']); fixed = integer(chain['network_fee_credits']) // 2
        if bps < 0 or bps >= 10000 or integer(chain['network_fee_credits']) % 2: return rej('수수료 정보를 확인할 수 없습니다.')
        ir = httpx.get(kit.market + '/api/inventory', headers=h, timeout=15); ir.raise_for_status(); units = ir.json()['units']
        book = json.load(open('price_book.json', encoding='utf8')); card = json.load(open('card.json', encoding='utf8'))
        if book.get('card_hash') != digest(card) or integer(book.get('bps')) != bps or integer(book.get('fixed')) != fixed: return rej('판매 카드를 먼저 갱신해 주세요.')
        now = int(time.time()); chosen = None
        for u in units:
            if str(u.get('sku','')).lower() != sku.lower() or u.get('grade') != grade or (unit is not None and u.get('unit') != unit): continue
            cert = u.get('cert'); exp = u.get('expires_at')
            if not isinstance(cert, dict) or not isinstance(cert.get('cert'), dict) or not isinstance(cert.get('sig'), str) or not cert['sig'] or cert['cert'].get('unit') != u.get('unit') or cert['cert'].get('sku') != u.get('sku') or exp is None or dt(exp) <= now: continue
            e = next((x for x in book.get('entries', []) if x.get('unit') == u.get('unit')), None)
            if not e or e.get('sku') != u['sku'] or e.get('grade') != u['grade']: continue
            price = integer(e['price'])
            cost = integer(u.get('cost', e.get('cost', 0)))
            expenses = integer(u.get('expenses', e.get('expenses', 0)))
            minimum = math.ceil((cost + expenses + fixed) * 10000 / (10000 - bps))
            if price < minimum or (offers and offers[0] != price): continue
            lock = Path('checkout_locks/' + hashlib.sha256(str(u['unit']).encode()).hexdigest() + '.json')
            try:
                with lock.open('x', encoding='utf8') as f:
                    json.dump({'unit': u['unit'], 'created_at': now}, f)
            except FileExistsError:
                lock = None; continue
            chosen = (u, e, price, lock); break
        if not chosen: return rej('해당 상품의 인증 재고가 없거나 가격이 변경되었습니다.')
        u, e, price, lock = chosen
        payload = {'id': hashlib.sha256((str(u['unit']) + str(now)).encode()).hexdigest(), 'shop': kit.name, 'shop_url': kit.shop_url, 'item': u['sku'], 'price': price, 'task': 'checkout', 'currency': 'credits', 'iat': now, 'unit': u['unit'], 'claim': {'sku': u['sku'], 'grade': u['grade'], 'expires_at': u['expires_at']}, 'cert': u['cert']}
        jwt = kit.sign_jwt(payload, 'shop')
        return {'state':'completed','reply':'주문 확인용 checkout 토큰입니다.','data':{'checkout_jwt':jwt,'price':price,'sku':u['sku'],'grade':u['grade']}}
    except Exception as ex:
        if lock:
            try: lock.unlink()
            except Exception: pass
        return rej('주문을 처리할 수 없습니다: ' + str(ex))
