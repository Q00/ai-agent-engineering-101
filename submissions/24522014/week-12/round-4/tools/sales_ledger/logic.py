import httpx, time, json
from collections import defaultdict

def median(xs):
    if not xs: return None
    ys=sorted(float(x) for x in xs); n=len(ys); z=(ys[(n-1)//2]+ys[n//2])/2
    return int(z) if z.is_integer() else z

def stamp(x):
    for k in ('timestamp','created_at','ts','time'):
        v=x.get(k)
        if isinstance(v,(int,float)): return float(v)
        if isinstance(v,str):
            try: return float(v)
            except: pass
    return None

def run(args, kit):
    cutoff=time.time()-21600; after=args.get('after'); rows_all=[]
    if after is None:
        try:
            with open('review.json',encoding='utf-8') as f: after=int(json.load(f).get('start_seq') or 0) or None
        except Exception: after=None
    for _ in range(40):
        p={}
        if after is not None: p['after']=str(after)
        r=httpx.get(kit.market+'/api/ledger',params=p,timeout=20); r.raise_for_status(); o=r.json()
        rows=o if isinstance(o,list) else (o.get('events',o.get('ledger',o.get('settle',[]))) if isinstance(o,dict) else [])
        if not isinstance(rows,list): rows=[]
        rows_all.extend(rows)
        if not rows: break
        last=rows[-1] if isinstance(rows[-1],dict) else {}; seq=last.get('seq',last.get('sequence'))
        if seq is None or len(rows)<500 or seq==after: break
        after=seq
    agg=defaultdict(lambda:{'name':'','sales':0,'prices':[],'costs':[]})
    for x in rows_all:
        if not isinstance(x,dict): continue
        t=stamp(x)
        if t is not None and t<cutoff: continue
        kind=str(x.get('kind',x.get('type',''))).lower(); d=x.get('data',{}) if isinstance(x.get('data'),dict) else {}
        sku=d.get('sku') or d.get('item_sku') or x.get('sku')
        if not sku: continue
        a=agg[sku]; a['name']=str(d.get('name') or d.get('item_name') or x.get('name') or a['name'])[:20]
        if 'settle' in kind or 'sale' in kind or 'sold' in kind:
            a['sales']+=1; p=d.get('amount',d.get('sale_price',d.get('price',x.get('amount',x.get('price')))))
            if p is not None:
                try: a['prices'].append(float(p))
                except: pass
        elif 'supply' in kind:
            q=d.get('qty',d.get('quantity',1)); total=d.get('total',d.get('amount'))
            try:
                if float(q)>0 and total is not None: a['costs'].append(float(total)/float(q))
            except: pass
    out=[]; prices={}
    for sku,a in agg.items():
        if a['sales']:
            m=median(a['prices']); prices[sku]=m
            out.append({'sku':sku,'name':a['name'],'sales_count':a['sales'],'sale_price_median':m,'cost_median':median(a['costs'])})
    out.sort(key=lambda z:(-z['sales_count'],z['sku']))
    if not getattr(kit,'testing',False) and prices:
        with open('sales_prices.json','w',encoding='utf-8') as f: json.dump(prices,f,ensure_ascii=False,separators=(',',':'))
        with open('sales_prices_at.json','w',encoding='utf-8') as f: json.dump({'at':time.time()},f,separators=(',',':'))
    return {'sales':out[:25]}
