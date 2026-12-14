import httpx, time, uuid

SKU = 'G0026722f'
PRICE = 3200
CARD = 'https://market.ourolabs.ai/entities/clearing/.well-known/agent-card.json'

def unit_of(x):
    if not isinstance(x, dict): return None
    u = x.get('unit_id', x.get('unit', x.get('id')))
    if isinstance(u, dict): u = u.get('id', u.get('unit_id'))
    return u

def available(x):
    if not isinstance(x, dict) or x.get('sku') != SKU: return False
    try: q = int(x.get('quantity', 1))
    except Exception: q = 0
    return q > 0 and x.get('status', 'available') not in ('sold','settled') and bool(unit_of(x))

def walk(v, out):
    if isinstance(v, dict):
        if available(v): out.append(v)
        for z in v.values(): walk(z, out)
    elif isinstance(v, list):
        for z in v: walk(z, out)

def run(args, kit):
    card = httpx.get(CARD, timeout=10)
    if card.status_code != 200: raise RuntimeError('공식 clearing 카드 조회 실패: '+str(card.status_code))
    if kit.testing:
        inv = {'sku':SKU,'unit_id':'u-test','quantity':1,'grade':'B','status':'available'}
    else:
        r = httpx.get(kit.market.rstrip('/')+'/api/inventory', headers={'Authorization':'Bearer '+kit.token('shop')}, timeout=15)
        if r.status_code != 200: raise RuntimeError('인증 재고 조회 실패: '+str(r.status_code))
        found=[]; walk(r.json(), found)
        if len(found) != 1: raise RuntimeError('G0026722f 판매 가능 재고가 정확히 1개가 아닙니다')
        inv=found[0]
    u=unit_of(inv); now=int(time.time())
    payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':SKU,'price':PRICE,'task':'checkout-'+uuid.uuid4().hex,'currency':'credits','iat':now,'unit':u}
    return {'reply':'G0026722f 재고 1개를 확인했습니다. 3200 credits checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'sku':SKU,'unit_id':u,'price_credits':PRICE,'inventory':inv},'state':'completed'}
