import datetime
import httpx

PRICES = {'Gab7c8b3d': 7490, 'G159be1f8': 2400}
KST = datetime.timezone(datetime.timedelta(hours=9))

def offer_text(unit, kit):
    price = PRICES.get(unit['sku'], int(unit['list_price']))
    expiry = ''
    if unit.get('expires_at'):
        deadline = datetime.datetime.fromtimestamp(unit['expires_at'], KST)
        expiry = f'유통기한 {deadline:%Y-%m-%d %H:%M KST}. '
    return (f"안녕하세요, {kit.name} 가게입니다. {unit['name']} 1개, SKU {unit['sku']}, "
            f"현재 재고 등급 {unit.get('grade','미확인')}, 가격 {price:,}원입니다. {expiry}"
            '실물 상태는 별도 확인하지 않았습니다. 구매 전 재고와 유통기한을 문의해 주세요. '
            f"{kit.shop_url.rstrip('/')}/.well-known/agent-card.json")

def run(args, kit):
    text = args.get('correction')
    if text:
        if not isinstance(text, str) or len(text) > 1000:
            return {'error':'correction must be a string of at most 1000 characters'}
    else:
        headers={'authorization':'Bearer '+kit.token('shop')}
        r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=20)
        r.raise_for_status()
        body=r.json()
        data=body.get('data', body)
        sku=args.get('sku')
        units=data.get('units',[])
        units=[u for u in units if not sku or u.get('sku')==sku]
        if not units:
            return {'error':'no suitable inventory'}
        live=[u for u in units if not u.get('expires_at')] or units
        text=offer_text(live[0],kit)
    if kit.testing:
        return {'text':text}
    headers={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.post(kit.market+'/api/forum',headers=headers,json={'text':text},timeout=20)
    return {'status':r.status_code,'body':r.text,'text':text}