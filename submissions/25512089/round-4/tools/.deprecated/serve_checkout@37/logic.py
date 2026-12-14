import httpx, uuid, time, re

def run(args, kit):
    text=str(args.get('text') or '')
    data=args.get('data') or {}
    if not isinstance(data,dict): data={}
    if kit.testing:
        units=[{'sku':'WATER-C','unit':'unit-c-1','grade':'C','cert':'cert-c-1','expiry':'2099-12-31','price':2850,'cost':2000},{'sku':'WATER-B','unit':'unit-b-1','grade':'B','cert':'cert-b-1','expiry':'2099-12-31','price':3100,'cost':2200}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    sku=str(data.get('sku') or '').strip(); grade=str(data.get('grade') or '').strip().upper()
    gm=re.search(r'([A-Z])\s*등급',text,re.I)
    if gm: grade=gm.group(1).upper()
    if grade and grade not in ('A','B','C'): return {'state':'rejected','reply':'지원하지 않는 등급입니다.'}
    qty=int(data.get('qty') or data.get('quantity') or 0)
    if not qty:
        qm=re.search(r'(\d+)\s*(?:개|병)',text); qty=int(qm.group(1)) if qm else 1
    if qty<1: return {'state':'rejected','reply':'구매 수량은 1개 이상이어야 합니다.'}
    if not sku:
        for u in units:
            if str(u.get('sku','')).lower() in text.lower() or '생수' in text or '물' in text: sku=str(u.get('sku')); break
    today=time.strftime('%Y-%m-%d')
    ms=[u for u in units if str(u.get('sku','')).lower()==sku.lower() and (not grade or str(u.get('grade','')).upper()==grade) and str(u.get('expiry','9999-12-31'))>=today]
    if len(ms)<qty: return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효 재고가 없습니다.'}
    u=ms[0]; price=int(u.get('price') or u.get('sell_price') or 0); cost=int(u.get('cost') or u.get('unit_cost') or 0)
    if price<=0 or (cost and price<=cost): return {'state':'rejected','reply':'현재 판매 가능한 수익성 있는 상품이 아닙니다.'}
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 1개 구매를 확인했습니다. 가격은 {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}