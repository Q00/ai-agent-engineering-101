import time, httpx
WANT=['삼겹살','사과','휴지','세제','식빵','김치','우유','라면','쌀','계란','두부','샴푸','치약','비누']

def run(args, kit):
    H={'authorization':'Bearer '+kit.token('shop')}
    mc=int(args.get('max_cost',2000000)); q=max(1,min(3,int(args.get('qty',2))))
    rs=httpx.get(kit.market+'/api/restock',headers=H,timeout=8).json()
    if not rs.get('open') and not kit.testing:
        return {'open':False,'opens_at':rs.get('opens_at'),'now':rs.get('now')}
    inv=httpx.get(kit.market+'/api/inventory',headers=H,timeout=8).json()
    spent=sum(float(u.get('cost',0)) for u in inv.get('units',[]) if u.get('grade')!='expired')
    surge={s['sku'] for s in inv.get('surge',[])}
    have={}
    for u in inv.get('units',[]): have[u['sku']]=have.get(u['sku'],0)+1
    cat=httpx.get(kit.market+'/api/catalog',headers=H,timeout=15).json()
    if isinstance(cat,dict): cat=cat.get('items') or cat.get('catalog') or []
    c=[x for x in cat if x['sku'] not in surge and int(x['list_price'])<=300000 and any(w in x['name'] for w in WANT)]
    def key(x):
        f=x.get('kind')=='food'
        long=(not f) or int(x.get('shelf_hours') or 0)>=72
        return (not long, f, int(x['list_price']))
    c.sort(key=key)
    out=[];t0=time.time()
    for x in c:
        if kit.testing or time.time()-t0>150 or spent>=mc: break
        n=q-have.get(x['sku'],0)
        if n<=0: continue
        r=httpx.post(kit.market+'/api/supply',json={'sku':x['sku'],'qty':n},headers=H,timeout=10)
        if r.status_code==429:
            time.sleep(11); continue
        if r.status_code!=200: out.append([x['sku'],r.status_code]); break
        j=r.json(); spent+=int(x['list_price'])*0.55*n
        out.append([x['sku'],n,j.get('balance')])
        time.sleep(10.5)
    return {'bought':out,'est_spent':int(spent)}
