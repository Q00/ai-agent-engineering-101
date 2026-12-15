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
    if any(x in text.lower() for x in ('accept','purchase')) or any(x in text for x in ('수락','구매할게','주문할게','결제','등급','유통기한','만료','마감','예산','배송')):
        return {'reply':'확인을 위해 상품·수량과 필요한 조건을 먼저 확인하겠습니다.', 'state':'input_required'}
    if getattr(kit, 'testing', False):
        body = {'round':4,'units':[{'unit':'u1','sku':'G3314','grade':'B','list_price':2707,'expires_at':'2026-12-01','name':'상품'}]}
    else:
        headers = {'Authorization': 'Bearer ' + kit.token('shop'), 'Accept':'application/json'}
        with httpx.Client(base_url=kit.market, headers=headers, timeout=15) as c:
            r = c.get('/api/inventory')
            r.raise_for_status()
            body = r.json()
    if not isinstance(body, dict): body = {'round':4,'units':[]}
    raw = body.get('units', [])
    if not isinstance(raw, list): raw = []
    units = [{k:u.get(k) for k in ('unit','sku','grade','list_price','expires_at','name')} for u in raw if isinstance(u,dict)]
    return _reply({'round':body.get('round',4),'units':units}, text, int(time.time()))
