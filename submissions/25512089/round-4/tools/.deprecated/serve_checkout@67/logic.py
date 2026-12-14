import httpx, uuid, time, re

def run(args, kit):
    d=args.get('data') or {}; text=str(args.get('text') or '')
    sku=str(d.get('sku') or '').strip()
    if kit.testing:
        units=[{'sku':'WATER-500','unit':'unit-1','grade':'C','cert':'cert-1','expires_at':int(time.time())+86400,'price':2850},{'sku':'RICE-1KG','unit':'unit-2','grade':'B','cert':'cert-2','expires_at':int(time.time())+86400,'price':3100}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    q=(text+' '+str(d)).lower(); grade=None
    m=re.search(r'(?:grade|등급)\s*([abc])',q) or re.search(r'([abc])\s*등급',q)
    if m: grade=m.group(1).upper()
    aliases={'WATER-500':['water-500','water','생수','물'],'RICE-1KG':['rice-1kg','rice','쌀']}
    product_skus=[]
    if sku: product_skus=[sku.lower()]
    else:
        for s,als in aliases.items():
            if any(a in q for a in als): product_skus.append(s.lower())
    chosen=None
    for u in units:
        us=str(u.get('sku','')).lower()
        if not product_skus or us not in product_skus: continue
        if grade and str(u.get('grade','')).upper()!=grade: continue
        exp=u.get('expires_at') or u.get('expiry') or u.get('expires')
        if exp and isinstance(exp,(int,float)) and exp<=time.time(): continue
        if exp and isinstance(exp,str) and exp[:10] < time.strftime('%Y-%m-%d'): continue
        chosen=u; break
    if not chosen: return {'state':'rejected','reply':'요청하신 상품 또는 등급의 유효한 재고가 없습니다.'}
    price=int(chosen.get('price',2850 if str(chosen.get('grade','')).upper()=='C' else 3100))
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':chosen['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':chosen['unit'],'claim':chosen['grade'],'cert':chosen['cert']}
    return {'state':'completed','reply':f"{chosen['sku']} {chosen['grade']}등급 1개를 {price}크레딧에 구매하실 수 있습니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
