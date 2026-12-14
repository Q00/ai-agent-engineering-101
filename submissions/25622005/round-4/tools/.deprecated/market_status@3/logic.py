import json, os, time, httpx

def run(args, kit):
    base=kit.market.rstrip('/')
    path='market_status_state.json'
    state={'seq':0}
    if args.get('reset'):
        state={'seq':0}
    elif os.path.exists(path):
        try: state=json.load(open(path))
        except: pass
    seq=int(state.get('seq',0)); rows=[]
    after=seq
    with httpx.Client(timeout=10) as c:
        for _ in range(100):
            r=c.get(base+'/api/ledger',params={'after':after})
            if r.status_code!=200: break
            x=r.json()
            batch=x if isinstance(x,list) else x.get('ledger',x.get('items',x.get('data',[])))
            if not batch: break
            rows.extend(batch)
            ns=max([int(z.get('seq',after)) for z in batch] or [after])
            if ns<=after: break
            after=ns
            if len(batch)<500: break
    if rows:
        state={'seq':max(int(z.get('seq',seq)) for z in rows)}
        try: json.dump(state,open(path,'w'))
        except: pass
    now=int(time.time()); cutoff=now-3600; stats={}; shops={}; mine=[]; broken=0
    myurl=getattr(kit,'shop_url','')
    for z in rows:
        if z.get('kind')=='broken':
            d=z.get('data',{});
            if d.get('shop')==myurl: broken+=1
        if z.get('kind')!='settle' or int(z.get('ts',0))<cutoff: continue
        d=z.get('data',{}); key=(d.get('sku'),d.get('grade'))
        q=stats.setdefault(key,[]); q.append(int(d.get('amount',0)))
        if d.get('shop')==myurl: mine.append({'sku':d.get('sku'),'grade':d.get('grade'),'amount':d.get('amount')})
        s=d.get('shop'); shops[s]=shops.get(s,0)+1
    def api(c,p):
        try:
            r=c.get(base+p); return r.json() if r.status_code==200 else None
        except: return None
    with httpx.Client(timeout=8) as c:
        inv=api(c,'/api/shops'); board=api(c,'/api/board'); village=api(c,'/api/village'); forum=api(c,'/api/forum?limit=20')
    sm=[]
    for k,v in stats.items():
        v.sort(); sm.append({'sku':k[0],'grade':k[1],'n':len(v),'min':v[0],'mid':v[len(v)//2],'max':v[-1]})
    out={'seq':state['seq'],'recent_settle':sm,'top_shops':sorted(shops.items(),key=lambda x:-x[1])[:5],'my_settle':mine[-20:],'my_broken':broken,'shops_summary':inv,'board':board,'village':village,'forum':forum}
    text=json.dumps(out,ensure_ascii=False,separators=(',',':'))
    return text[:1500]