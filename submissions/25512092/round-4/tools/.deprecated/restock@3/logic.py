import httpx, json, os, time, math

def get(path, kit):
    r=httpx.get(kit.market+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    return r.json()

def run(args, kit):
    inv=get('/api/inventory',kit)
    if not inv.get('restock',{}).get('open'): return {'ok':False,'error':'공급 창이 닫혔습니다'}
    cat=get('/api/catalog',kit)
    units=cat.get('items',cat.get('catalog',cat.get('units',[])))
    try: rows=json.load(open('ledger.json')) if os.path.exists('ledger.json') else []
    except: rows=[]
    demand=' '.join(str(x) for x in rows if not x.get('sold',False))
    priority=['보리','보리차','커피','빵','채소','장류','찌개','국수','해조류','과자']
    def score(x):
        s=str(x.get('name',''))+str(x.get('category',''))
        return sum((len(priority)-i)*10 for i,p in enumerate(priority) if p in s)+(100 if any(k in demand and k in s for k in priority) else 0)
    choices=[]
    for x in units:
        cost=int(x.get('cost',x.get('wholesale_price',0)) or 0)
        if not cost or str(x.get('grade','')).upper()=='C': continue
        kind=str(x.get('kind','food')).lower(); name=str(x.get('name',''))
        q=max(1,math.ceil(10000/cost))
        if kind not in ('food','식품') and q>2: q=2
        if any(k in name for k in ['빵','채소']): q=min(q,2)
        if q*cost>=10000: choices.append((score(x),x,q,cost))
    choices.sort(reverse=True,key=lambda z:z[0])
    chosen=choices[:3]
    if len(chosen)<3: return {'ok':False,'error':'조건을 만족하는 C등급 제외 후보가 3종 미만'}
    total=sum(q*c for _,x,q,c in chosen)
    while total>30000 and chosen:
        _,x,q,c=chosen[-1]
        if q>1: chosen[-1]=(chosen[-1][0],x,q-1,c); total-=c
        else: chosen.pop(); total-=q*c
    if len(chosen)<3 or any(q*c<10000 for _,x,q,c in chosen): return {'ok':False,'error':'창당 예산 또는 품목별 최소액 조건을 충족할 수 없습니다'}
    results=[]
    for _,x,q,c in chosen:
        sku=x.get('sku'); quote=get('/api/supply/quote?sku='+str(sku)+'&qty='+str(q),kit)
        if quote.get('grade','').upper()=='C' or any(str(u.get('grade','')).upper()=='C' for u in quote.get('units',[])): continue
        body={'sku':sku,'qty':q}; r=httpx.post(kit.market+'/api/supply',json=body,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
        if r.status_code!=402: continue
        qu=r.json(); pay=qu.get('quote',qu); p=pay.get('pay',{})
        tx=kit.pay(p['to'],int(p['wei']),'0x'+p['data'].replace('0x',''),role='shop')
        done=httpx.post(kit.market+'/api/supply',json={'quote':pay.get('quote',qu.get('quote')),'tx_hash':tx},headers={'authorization':'Bearer '+kit.token('shop')},timeout=30)
        results.append({'sku':sku,'qty':q,'status':done.status_code,'result':done.json()})
    return {'ok':bool(results),'purchases':results,'total_target':total}
