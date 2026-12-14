import httpx, uuid, time, re

def run(args, kit):
    text=str(args.get('text') or ''); data=args.get('data') or {}
    if not isinstance(data,dict): data={}
    if kit.testing:
        units=[{'sku':'water','unit':'u-test-1','grade':'C','cert':'cert-test','expires_at':'2099-12-31T23:59:59Z','price':2850,'qty':1}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json().get('units',[])
    sku=str(data.get('sku') or '').strip().lower(); grade=str(data.get('grade') or '').strip().upper()
    try: qty=int(data.get('qty') or data.get('quantity') or 1)
    except: qty=1
    if qty<1:return {'state':'rejected','reply':'구매 수량은 1개 이상이어야 합니다.'}
    low=text.lower(); aliases={'생수':'water','물':'water','rice':'rice','쌀':'rice','계란':'eggs','달걀':'eggs','김치':'kimchi','차':'tea','두부':'tofu'}
    if not sku:
        for k,v in aliases.items():
            if k in low: sku=v; break
    if not sku:return {'state':'rejected','reply':'상품명 또는 SKU를 확인해 주세요.'}
    m=re.search(r'([abc])\s*등급',low,re.I)
    if not grade and m: grade=m.group(1).upper()
    today=time.strftime('%Y-%m-%d',time.gmtime())
    def expired(u):
        x=str(u.get('expires_at') or u.get('expiry') or '')
        return bool(x and x[:10]<today)
    candidates=[]
    for u in units:
        us=str(u.get('sku','')).lower(); ug=str(u.get('grade','')).upper()
        if not(us==sku or sku in us or us in sku) or (grade and ug!=grade) or expired(u): continue
        if int(u.get('qty',u.get('quantity',1)) or 0)>=qty:candidates.append(u)
    if not candidates:return {'state':'rejected','reply':'요청하신 상품, 등급 또는 수량의 재고가 없습니다.'}
    u=candidates[0]; price=int(u.get('price') or u.get('sell_price') or u.get('listing_price') or (2850 if str(u.get('grade','')).upper()=='C' else 3100))
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 {price}크레딧 상품의 결제 정보를 발급했습니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
