import re,time,uuid,httpx,math

def run(a,kit):
    t=str(a.get('text') or ''); d=a.get('data') or {}
    s=str(d.get('sku') or d.get('item') or '').strip()
    if not s:
        m=re.search(r'([A-Za-z][A-Za-z0-9_.-]{5,}|생수|물|김치|커피|귀리)',t,re.I); s=m.group(1) if m else ''
    g=str(d.get('grade') or d.get('claim') or '').upper()
    if not g:
        m=re.search(r'([ABC])\s*등급',t,re.I); g=m.group(1).upper() if m else ''
    q=d.get('qty',d.get('quantity',1))
    m=re.search(r'(\d+)\s*(?:개|병|팩|봉|ea)',t,re.I)
    if m: q=m.group(1)
    try: q=int(q)
    except: return {'state':'rejected','reply':'수량을 확인해 주세요.'}
    if q<1: return {'state':'rejected','reply':'수량을 확인해 주세요.'}
    if kit.testing:
        us=[{'sku':'G00b8acf0','name':'생수','unit':'u1','grade':'C','cert':'c1','list_price':5400,'cost':2415}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); us=r.json().get('units',[])
    now=time.time(); ms=[]
    for u in us:
        sku=str(u.get('sku','')); name=str(u.get('name',''))
        match=(not s or s.lower() in sku.lower() or s.lower() in name.lower() or (s in ('생수','물') and '생수' in name))
        exp=u.get('expires_at')
        if match and (not g or str(u.get('grade','')).upper()==g) and (not exp or float(exp)>now):
            try: cost=float(u['cost'])
            except: continue
            storage=float(u.get('storage_due',0) or 0)
            safe=math.ceil((cost+storage+210)/0.99)
            listed=int(u.get('list_price',0) or 0)
            u['_price']=max(safe,listed) if listed else safe
            if u.get('unit') and u.get('cert'): ms.append(u)
    if len(ms)<q: return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효한 재고가 없습니다.'}
    u=ms[0]; price=u['_price']; grade=str(u.get('grade','')).upper()
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(a.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':grade,'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name',u['sku'])} {grade}등급 {price}크레딧으로 주문 가능합니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
