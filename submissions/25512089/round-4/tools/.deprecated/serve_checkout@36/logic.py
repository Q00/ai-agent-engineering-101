import httpx, uuid, time

def run(args, kit):
    text=str(args.get('text') or '')
    data=args.get('data') or {}
    sku_req=str(data.get('sku') or '')
    req=(text+' '+sku_req).lower()
    if sku_req and sku_req!='G00b8acf0':
        return {'state':'rejected','reply':'요청하신 상품은 취급하지 않습니다.'}
    if not any(x in req for x in ('생수','물','g00b8acf0')):
        return {'state':'rejected','reply':'현재 생수 주문만 지원합니다.'}
    upper=text.upper()
    grade=next((g for g in ('A','B','C') if g in upper),None)
    qty=1
    for word in text.replace('개',' ').split():
        try:
            n=int(word)
            if 0<n<=20: qty=n
        except ValueError: pass
    if kit.testing:
        units=[{'unit':'u-test-c','sku':'G00b8acf0','name':'몽베스트 생수','grade':'C','cert':{'unit':'u-test-c','sku':'G00b8acf0'},'expires_at':4102444800,'cost':2060},{'unit':'u-test-b','sku':'G00b8acf0','name':'몽베스트 생수','grade':'B','cert':{'unit':'u-test-b','sku':'G00b8acf0'},'expires_at':4102444800,'cost':2415}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        r.raise_for_status(); units=r.json()['units']
    now=time.time()
    eligible=[u for u in units if u.get('sku')=='G00b8acf0' and (not grade or u.get('grade')==grade) and float(u.get('expires_at',0))>now]
    if len(eligible)<qty:
        return {'state':'rejected','reply':'요청하신 등급 또는 수량의 유효한 재고가 부족합니다.'}
    u=eligible[0]
    price={'A':3300,'B':3100,'C':2850}.get(u.get('grade'),2850)
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name','생수')} {u['grade']}등급 {price:,}크레딧, {qty}개 주문을 확인했습니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
