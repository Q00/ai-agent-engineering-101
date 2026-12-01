import sys, time
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path.cwd()))

def _reply(body, text, now):
    from shop.presence import availability_reply
    return availability_reply(body, text, now)

def run(args, kit):
    import httpx
    text = str(args.get('text') or '')
    low = text.lower()
    accept_words = ('accept', 'purchase', 'buy', 'checkout', 'order')
    accept_ko = ('수락', '구매할게', '구매하겠습니다', '주문할게', '주문하겠습니다', '결제할게', '결제하겠습니다', '살게')
    negotiate = ('가격', '흥정', '협상', '예산', '배송', '마감', '수량')
    if any(x in low for x in accept_words) or any(x in text for x in accept_ko) or any(x in text for x in negotiate):
        return {'defer': True}
    if getattr(kit, 'testing', False):
        body = {'round': 4, 'units': [{'unit':'u1','sku':'G3314c8d9','grade':'B','list_price':2707,'expires_at':1796083200,'name':'상품'}]}
    else:
        headers = {'Authorization': 'Bearer ' + kit.token('shop'), 'Accept':'application/json'}
        with httpx.Client(base_url=kit.market, headers=headers, timeout=15) as c:
            r = c.get('/api/inventory')
            r.raise_for_status()
            body = r.json()
    if not isinstance(body, dict):
        body = {'round': 4, 'units': []}
    raw = body.get('units', [])
    if not isinstance(raw, list): raw = []
    units = [{k:u.get(k) for k in ('unit','sku','grade','list_price','expires_at','name')} for u in raw if isinstance(u, dict)]
    return _reply({'round': body.get('round', 4), 'units': units}, text, int(time.time()))
