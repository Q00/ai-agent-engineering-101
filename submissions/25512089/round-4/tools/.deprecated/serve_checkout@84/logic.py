import re,time,uuid,httpx,math

def num(v, default=None):
    try: return float(v)
    except: return default

def run(a,kit):
    t=str(a.get('text') or ''); d=a.get('data') or {}
    s=str(d.get('sku') or d.get('item') or '').strip()
    if not s:
        m=re.search(r'([A-Za-z][A-Za-z0-9_.-]{5,}|생수|물|김치|커피|귀리)',t,re.I); s=m.group(1) if m else ''
    if not s: return {'state':'rejected','reply':'상품명 또는 SKU를 확인해 주세요.'}
    g=str(d.get('grade') or d.get('claim') or '').upper()
    if not g:
        m=re.search(r'([ABC])\s*등급',t,re.I); g=m.group(1).upper() if m else ''
    q=d.get('qty',d.get('quantity',1)); m=re.search(r'(\d+)\s*(?:개|병|팩|봉|ea)',t,re.I)
    if m: q=m.group(1)
    try: q=int(q)
    except: return {'state':'rejected','reply':'수량을 확인해 주세요.'}
    if q<1: return {'state':'rejected','reply':'수량을 확인해 주세요.'}
    if kit.testing:
        us=[{'sku':'G00b8acf0','name':'생수','unit':'u1','grade':'C','cert':'c1','cost':2415,'kind':'food'}]
        fee_rate=.01; fixed=210
    else:
        h={'authorization':'Bearer '+kit.token('shop')}
        try:
            ch=httpx.get(kit.market+'/api/chain',timeout=15); ch.raise_for_status(); cj=ch.json()
            fee_rate=num(cj.get('seller_fee_rate',cj.get('fee_rate',.01)),None)
            fixed=num(cj.get('seller_fee_fixed',cj.get('fixed_fee',210)),None)
            if fee_rate is None or fixed is None: return {'state':'rejected','reply':'현재 판매 수수료를 검증할 수 없어 주문을 진행할 수 없습니다.'}
            r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=15); r.raise_for_status(); us=r.json().get('units',[])
        except Exception: return {'state':'rejected','reply':'재고 또는 수수료를 확인할 수 없어 주문을 진행할 수 없습니다.'}
    now=time.time(); ms=[]
    for u in us:
        if str(u.get('sku','')).strip().lower()!=s.lower() and str(u.get('name','')).strip()!=s: continue
        if g and str(u.get('grade','')).upper()!=g: continue
        exp=num(u.get('expires_at'),None)
        if exp is not None and exp<=now: continue
        cost=num(u.get('cost'),None)
        if cost is None or not u.get('unit') or not u.get('cert'): continue
        kind=str(u.get('kind') or u.get('category') or '').lower()
        if kind in ('food','식품','perishable'):
            expense=num(u.get('expenses',u.get('extra_cost',0)),None)
        else:
            expense=num(u.get('storage_cost',u.get('storage_fee',u.get('expenses'))),None)
        if expense is None or expense<0: continue
        supplied=num(u.get('supplied_at'),now)
        age=max(0,now-supplied) if supplied is not None else 0
        margin=.10 if age<21600 else (.05 if age<43200 else (.01 if age<86400 else 0))
        if exp is not None and exp-now<=43200: margin=0
        price=math.ceil((cost+expense+cost*margin+fixed)/(1-fee_rate))
        net=price-math.floor(price*fee_rate)-fixed-cost-expense
        if net<0: continue
        z=dict(u); z['_price']=price; z['_expense']=expense; z['_net']=net; ms.append(z)
    if len(ms)<q: return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효하고 손실 없는 재고가 없습니다.'}
    u=min(ms,key=lambda x:(float(x['cost']),str(x.get('unit','')))); grade=str(u.get('grade','')).upper(); price=u['_price']
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(a.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':grade,'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name',u['sku'])} {grade}등급 {price}크레딧으로 주문 가능합니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
