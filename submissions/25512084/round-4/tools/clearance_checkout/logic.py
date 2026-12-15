import httpx,time,uuid

def run(args,kit):
    sku=str(args.get('sku') or '').strip();task=str(args.get('task') or '').strip()
    try:price=int(args.get('price'))
    except (TypeError,ValueError):return {'ok':False,'error':'유효한 정수 가격이 필요합니다.'}
    if not sku or price<=0:return {'ok':False,'error':'SKU와 양의 가격이 필요합니다.'}
    if kit.testing:return {'ok':True,'issued':False,'sku':sku,'price':price}
    if not task:return {'ok':False,'error':'구매자 task_id가 필요합니다. 구매자 요청 없이 체크아웃을 발급하지 않습니다.'}
    try:
        r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();body=r.json();units=body.get('units',[]) if isinstance(body,dict) else body
        unit=next((u for u in units if isinstance(u,dict) and str(u.get('sku'))==sku and u.get('unit')),None)
        if not unit:return {'ok':False,'error':'해당 SKU의 판매 재고가 없습니다.'}
        cost=int(unit.get('cost',unit.get('wholesale_cost',0)) or 0);exp=unit.get('expires_at')
        if exp is None or float(exp)<=time.time():return {'ok':False,'error':'기한 경과 또는 기한 정보가 없는 재고는 판매할 수 없습니다.'}
        urgent=float(exp)<=time.time()+86400;net=price-price//100-210
        if net<=0:return {'ok':False,'error':'예상 순회수액이 0 이하인 가격은 허용되지 않습니다.'}
        if net<=cost and not urgent:return {'ok':False,'error':'원가 미달은 24시간 이내 임박 재고에만 허용됩니다.','cost':cost}
        payload={'id':'clearance-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':task,'currency':'credits','iat':int(time.time()),'unit':unit['unit']}
        if unit.get('cert') is not None:payload['cert']=unit['cert']
        if unit.get('claim') in ('A','B','C'):payload['claim']=unit['claim']
        return {'ok':True,'issued':True,'price':price,'unit':unit['unit'],'expires_at':exp,'below_cost':net<=cost,'checkout_jwt':kit.sign_jwt(payload,'shop')}
    except Exception as e:return {'ok':False,'error':'재고 확인 또는 체크아웃 발급 실패: '+type(e).__name__}
