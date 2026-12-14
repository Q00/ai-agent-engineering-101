import httpx, time, uuid, re

def run(args, kit):
    text=str(args.get('text') or '').strip()
    data=args.get('data') or {}
    if kit.testing:
        units=[{'sku':'WATER-C','unit':'u-water-c-1','grade':'C','cert':'cert-c','expires_at':int(time.time())+86400,'price':2850,'name':'생수'}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
        r.raise_for_status(); units=r.json()['units']
    requested_sku=str(data.get('sku') or data.get('item') or '').strip().lower()
    requested_product=str(data.get('product') or '').strip().lower()
    grade=str(data.get('grade') or '').upper()
    m=re.search(r'([abc])\s*등급',text.lower())
    if m: grade=m.group(1).upper()
    qty=int(data.get('qty') or (int(re.search(r'(\d+)\s*(?:개|병|팩|봉)',text).group(1)) if re.search(r'(\d+)\s*(?:개|병|팩|봉)',text) else 1))
    if qty<1: return {'state':'rejected','reply':'수량을 확인해 주세요.'}
    aliases={'생수':['생수','water'],'쌀':['쌀','rice'],'계란':['계란','egg'],'김치':['김치','kimchi'],'차':['차','tea'],'두부':['두부','tofu']}
    mentioned=[]
    for vals in aliases.values():
        if any(v in text.lower() or v in requested_product for v in vals): mentioned.extend(vals)
    if not requested_sku and not requested_product and not mentioned:
        return {'state':'rejected','reply':'구매하실 상품명이나 SKU를 알려 주세요.'}
    candidates=[]; now=int(time.time())
    for u in units:
        exp=u.get('expires_at',u.get('expiry',u.get('expires',now+1)))
        if not isinstance(exp,(int,float)) or exp<=now: continue
        sku=str(u.get('sku','')).lower(); names=(str(u.get('name',''))+' '+str(u.get('product',''))).lower()
        ok=(requested_sku and requested_sku==sku) or (requested_product and requested_product in names) or (mentioned and any(a in names or a in sku for a in mentioned))
        if ok and (not grade or str(u.get('grade','')).upper()==grade): candidates.append(u)
    if len(candidates)<qty: return {'state':'rejected','reply':'요청하신 상품의 유효 재고가 부족합니다.'}
    u=candidates[0]; price=int(data.get('price') or u.get('price') or u.get('sell_price') or 0)
    if price<=0: return {'state':'rejected','reply':'현재 판매 가격을 확인할 수 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 {price}크레딧 주문 결제 정보를 발급했습니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}