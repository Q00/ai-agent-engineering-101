import httpx, uuid, time, re, datetime

def parse(args):
    text=str(args.get('text') or '')
    d=args.get('data') if isinstance(args.get('data'),dict) else {}
    raw=d.get('sku') or args.get('sku')
    aliases={'water':'WATER','생수':'WATER','물':'WATER','rice':'RICE','쌀':'RICE','egg':'EGG','계란':'EGG','달걀':'EGG','kimchi':'KIMCHI','김치':'KIMCHI'}
    if raw: sku=aliases.get(str(raw).lower(),str(raw).upper())
    else:
        sku=None
        for k,v in aliases.items():
            if k in text.lower(): sku=v; break
    g=d.get('grade') or args.get('grade')
    if not g:
        m=re.search(r'([ABC])\s*등급',text,re.I); g=m.group(1).upper() if m else None
    q=d.get('qty') or d.get('quantity') or args.get('qty') or args.get('quantity')
    if q is None:
        m=re.search(r'(\d+)\s*(?:개|병|팩|봉)',text); q=int(m.group(1)) if m else 1
    try:q=int(q)
    except:q=0
    return sku,(str(g).upper() if g else None),q

def expired(u):
    x=u.get('expires_at') or u.get('expiry') or u.get('expires')
    if not x:return False
    try:
        if isinstance(x,(int,float)): return x<=time.time()
        return datetime.datetime.fromisoformat(str(x).replace('Z','+00:00')).timestamp()<=time.time()
    except:return False

def run(args,kit):
    sku,grade,qty=parse(args)
    allowed={'WATER','RICE','EGG','KIMCHI'}
    if sku not in allowed or qty<1:return {'state':'rejected','reply':'상품명과 수량을 확인해 주세요.'}
    if kit.testing:
        units=[{'sku':'WATER','unit':'u-water-c','grade':'C','cert':'cert-c','price':2850,'cost':2400},{'sku':'WATER','unit':'u-water-b','grade':'B','cert':'cert-b','price':3100,'cost':2500},{'sku':'RICE','unit':'u-rice-a','grade':'A','cert':'cert-r','price':5000,'cost':4200}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
    found=[]
    for u in units:
        if str(u.get('sku','')).upper()!=sku or (grade and str(u.get('grade','')).upper()!=grade) or expired(u):continue
        price=int(u.get('price') or u.get('sell_price') or 0); cost=int(u.get('cost') or 0)
        if price>cost:found.append((u,price))
    if len(found)<qty:return {'state':'rejected','reply':'요청하신 상품·등급의 재고가 부족합니다.'}
    toks=[]
    for u,p in found[:qty]:
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
        toks.append(kit.sign_jwt(payload,'shop'))
    return {'state':'completed','reply':f'{sku} {found[0][0].get("grade")}등급 {qty}개 주문을 확인했습니다.','data':{'checkout_jwt':toks[0] if qty==1 else toks}}
