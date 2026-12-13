import httpx, time, uuid, re
from datetime import datetime, timezone

def run(args, kit):
    text=str(args.get('text') or '')
    data=args.get('data') or {}
    if not isinstance(data,dict): data={}
    if kit.testing:
        units=[{'sku':'water-500ml','unit':'u-water-1','grade':'C','cert':'cert-water-1','name':'생수','price':2850,'expires_at':'2099-12-31T00:00:00Z'},{'sku':'rice-1kg','unit':'u-rice-1','grade':'B','cert':'cert-rice-1','name':'쌀','price':3100,'expires_at':'2099-12-31T00:00:00Z'}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    q=(text+' '+str(data)).lower(); sku=data.get('sku'); grade=data.get('grade')
    if not grade:
        m=re.search(r'([abc])\s*등급',q,re.I); grade=m.group(1).upper() if m else None
    mqty=re.search(r'(\d+)\s*(?:개|병|포|봉)',q); qty=int(data.get('qty') or data.get('quantity') or (mqty.group(1) if mqty else 1))
    if qty<1: return {'state':'rejected','reply':'수량은 1개 이상이어야 합니다.'}
    aliases={'water':['생수','물','water'],'rice':['쌀','rice'],'egg':['계란','달걀','egg'],'kimchi':['김치','kimchi'],'tea':['차','tea'],'tofu':['두부','tofu'],'vegetable':['채소','야채','vegetable'],'household':['생활','세제']}
    requested=[]
    if not sku:
        for key,words in aliases.items():
            if any(w in q for w in words): requested += words
        if not requested: return {'state':'rejected','reply':'구매할 상품명이나 SKU를 확인해 주세요.'}
    now=datetime.now(timezone.utc); avail=[]
    for u in units:
        names=' '.join(str(u.get(k,'')) for k in ('sku','name','product','title')).lower()
        if sku and str(u.get('sku'))!=str(sku): continue
        if not sku and not any(w in names for w in requested): continue
        if grade and str(u.get('grade','')).upper()!=grade: continue
        exp=u.get('expires_at') or u.get('expiry') or u.get('expires')
        if exp:
            try:
                if datetime.fromisoformat(str(exp).replace('Z','+00:00'))<=now: continue
            except Exception: pass
        avail.append(u)
    if len(avail)<qty: return {'state':'rejected','reply':'요청하신 상품·등급의 재고가 부족합니다.'}
    u=avail[0]; price=int(args.get('price') or u.get('price') or u.get('selling_price') or 0)
    if price<=0: return {'state':'rejected','reply':'유효한 판매 가격을 확인할 수 없습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 {price}크레딧입니다. 결제를 진행해 주세요.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
