import os,json,time,statistics,httpx

def run(args,kit):
    dry=args.get('dry',False); f=args.get('fixture',{})
    hasold='old' in f
    old=f.get('old') if hasold else (json.load(open('data/trend.json')) if os.path.exists('data/trend.json') else {})
    counts=old.get('counts',{}); amounts=old.get('amounts',{}); cursor=old.get('cursor',0 if hasold else 29000)
    events=f.get('events')
    if events is None:
        events=[]; after=cursor
        for _ in range(40):
            r=httpx.get(kit.market+'/api/ledger',params={'after':after},timeout=20); r.raise_for_status(); page=r.json()
            if not page: break
            events+=page; after=page[-1]['seq']
            if len(page)<500: break
    now=int(time.time())
    for e in events:
        cursor=max(cursor,e['seq'])
        if e.get('kind')!='settle': continue
        d=e.get('data',{}); s=d.get('sku'); ts=e.get('ts',now)
        if not s: continue
        counts.setdefault(s,[]).append(ts)
        amounts.setdefault(s,{}).setdefault(d.get('grade','C'),[]).append([ts,d.get('amount',0)])
    for s in list(counts): counts[s]=[x for x in counts[s] if x>=now-21600]
    for s in list(amounts):
        for g in list(amounts[s]):
            amounts[s][g]=[x for x in amounts[s][g] if x[0]>=now-10800]
            if not amounts[s][g]: del amounts[s][g]
        if not amounts[s]: del amounts[s]
    prices={}
    for s,gs in amounts.items():
        prices[s]={}
        for g,vs in gs.items():
            xs=sorted(x[1] for x in vs)
            prices[s][g]={'median':statistics.median(xs),'p25':statistics.quantiles(xs,n=4)[0] if len(xs)>=4 else xs[0],'n':len(xs)}
    cat=f.get('catalog')
    if cat is None: cat=json.load(open('data/catalog.json')) if os.path.exists('data/catalog.json') else {}
    top=[]
    for s,ts in counts.items():
        c=cat.get(s,{})
        if c.get('kind')=='food': top.append({'sku':s,'name':c.get('name',s),'sales_6h':len(ts),'list_price':c.get('list_price',0),'shelf_hours':c.get('shelf_hours',0)})
    top.sort(key=lambda x:x['sales_6h'],reverse=True)
    out={'cursor':cursor,'updated':now,'counts':counts,'amounts':amounts,'prices':prices,'top':top[:12]}
    if not dry:
        os.makedirs('data',exist_ok=True); json.dump(out,open('data/trend.json','w'),ensure_ascii=False)
    return out