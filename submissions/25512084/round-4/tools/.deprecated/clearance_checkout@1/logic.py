import httpx,time,uuid

def run(args,kit):
    sku=str(args.get('sku') or '').strip()
    try: price=int(args.get('price'))
    except (TypeError,ValueError): return {'ok':False,'error':'유효한 정수 가격이 필요합니다.'}
    if not sku or price<=0: return {'ok':False,'error':'SKU와 양의 가격이 필요합니다.'}
    if kit.testing: return {'ok':True,'issued':False,'sku':sku,'price':price}
    try:
        r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        r.raise_for_status(); body=r.json(); units=body.get('units',[]) if isinstance(body,dict) else body
        unit=next((u for u in units if isinstance(u,dict) and str(u.get('sku'))==sku and u.get('unit')),None)
        if not unit: return {'ok':False,'error':'해당 SKU의 판매 재고가 없습니다.'}
        cost=int(unit.get('cost',unit.get('wholesale_cost',0)) or 0)
        if price-price//100-210<=cost:
            minimum=cost+1
            while minimum-minimum//100-210<=cost: minimum+=1
            return {'ok':False,'error':'제시 가격은 원가와 예상 비용 회수선보다 낮습니다.','minimum_price':minimum}
        exp=unit.get('expires_at')
        if exp is not None and float(exp)<=time.time(): return {'ok':False,'error':'재고 기한이 지났습니다.'}
        payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task') or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':unit['unit']}
        if unit.get('cert') is not None: payload['cert']=unit['cert']
        if unit.get('claim') in ('A','B','C'): payload['claim']=unit['claim']
        jwt=kit.sign_jwt(payload,'shop')
        return {'ok':True,'issued':True,'price':price,'unit':unit['unit'],'checkout_jwt':jwt}
    except Exception as e:
        return {'ok':False,'error':'재고 확인 또는 체크아웃 발급 실패: '+type(e).__name__}
