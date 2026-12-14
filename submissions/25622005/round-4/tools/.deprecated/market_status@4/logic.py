import json, os, time, httpx

def unpack(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('ledger','items','data','records'):
            if isinstance(x.get(k),list): return x[k]
    return []

def run(args, kit):
    base=kit.market.rstrip('/'); fn='market_status_state.json'; state={'seq':0}
    if not args.get('reset') and os.path.exists(fn):
        try: state=json.load(open(fn))
        except: pass
    after=0 if args.get('reset') else int(state.get('seq',0)); rows=[]
    try:
        with httpx.Client(timeout=8) as c:
            for _ in range(200):
                r=c.get(base+'/api/ledger',params={'after':after})
                if r.status_code!=200: break
                batch=unpack(r.json())
                if not batch: break
                rows.extend(batch)
                new=max([int(z.get('seq',after)) for z in batch] or [after])
                if new<=after: break
                after=new
    except Exception: pass
    if rows:
        state={'seq':max(int(z.get('seq',after)) for z in rows)}
        try:
            with open(fn,'w') as f: json.dump(state,f)
        except Exception: pass
    now=int(time.time()); cutoff=now-3600; stats={}; top={}; mine=[]; broken=0
    my=getattr(kit,'shop_url','')
    for z in rows:
        d=z.get('data') or {}
        if z.get('kind')=='broken' and d.get('shop')==my: broken+=1
        if z.get('kind')!='settle' or int(z.get('ts',0))<cutoff: continue
        key=(d.get('sku'),d.get('grade')); a=stats.setdefault(key,[])
        try: a.append(int(d.get('amount',0)))
        except: pass
        s=d.get('shop'); top[s]=top.get(s,0)+1
        if s==my: mine.append({'sku':key[0],'grade':key[1],'amount':d.get('amount'),'seq':z.get('seq')})
    def get(c,p):
        try:
            r=c.get(base+p); return r.json() if r.status_code==200 else None
        except: return None
    with httpx.Client(timeout=6) as c:
        rawinv=get(c,'/api/shops'); board=get(c,'/api/board'); village=get(c,'/api/village'); forum=get(c,'/api/forum?limit=20')
    invsum={}
    if isinstance(rawinv,dict):
        source=rawinv.get('shops',rawinv.get('data',rawinv))
    else: source=rawinv
    if isinstance(source,list):
        for sh in source:
            if not isinstance(sh,dict): continue
            for it in sh.get('inventory',sh.get('stock',[])) or []:
                if isinstance(it,dict):
                    k=str((it.get('sku'),it.get('grade'))); invsum[k]=invsum.get(k,0)+int(it.get('qty',it.get('quantity',0)) or 0)
    elif isinstance(source,dict):
        invsum={'shops':len(source)}
    sm=[]
    for (sku,g),v in stats.items():
        if v:
            v.sort(); sm.append({'sku':sku,'grade':g,'n':len(v),'min':v[0],'mid':v[len(v)//2],'max':v[-1]})
    out={'seq':state.get('seq',after),'recent_settle':sm,'top_shops':sorted(top.items(),key=lambda x:-x[1])[:5],'my_settle':mine[-20:],'my_broken':broken,'inventory_totals':invsum,'board':board,'village':village,'forum':forum}
    return json.dumps(out,ensure_ascii=False,separators=(',',':'))[:1500]
