import httpx
KEYS=('units','items','inventory','stock','products','data','body')
META=('total_count','item_count','returned_count','next_offset','has_more')
def shape(raw):
    path=[];meta=[]
    while isinstance(raw,dict):
        meta.append({k:raw[k] for k in META if k in raw and (raw[k] is None or type(raw[k]) in (bool,int))})
        k=next((k for k in KEYS if isinstance(raw.get(k),(list,dict))),None)
        if k is None:raise ValueError('no stock list')
        path.append(k);raw=raw[k]
    if not isinstance(raw,list) or any(not isinstance(r,dict) for r in raw):raise ValueError('unexpected shape')
    fp=sorted(tuple(str(r.get(k,'')) for k in ('unit','sku','grade','expires_at')) for r in raw)
    totals=[m[k] for m in meta for k in ('total_count','item_count') if k in m]
    verified=bool(totals) and all(type(t) is int and t==len(raw) for t in totals) and all(m.get('next_offset') is None and not m.get('has_more') for m in meta) and all(x[0] for x in fp) and len(set(x[0] for x in fp))==len(fp)
    return {'path':path,'meta':meta,'rows':len(raw),'verified':verified,'first_row_keys':sorted(raw[0]) if raw else []},fp

def run(args,kit):
    if kit.testing:
        a,fp=shape({'data':{'total_count':1,'items':[{'unit':'test','sku':'G00000001'}]}})
        b,_=shape({'total_count':2,'items':[{'unit':'test'}],'next_offset':1})
        c,_=shape({'items':[{'unit':'test'}]})
        return {'ok':a['verified'] and not b['verified'] and not c['verified'] and len(fp)==1}
    with httpx.Client(timeout=4) as c:
        def get():
            r=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});r.raise_for_status();return shape(r.json())
        a,af=get();b,bf=get()
    return {'ok':True,'snapshot':b,'stable':a==b and af==bf}