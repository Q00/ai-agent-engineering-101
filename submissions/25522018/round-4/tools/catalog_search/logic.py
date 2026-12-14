import httpx,sys

def run(args,kit):
    try: sys.__stdout__.reconfigure(encoding='utf-8')
    except Exception: pass
    terms=args.get('terms') if isinstance(args,dict) else None
    if not isinstance(terms,list) or not terms or any(not isinstance(t,str) or not t.strip() for t in terms): return {'ok':False,'error':'terms required'}
    limit=args.get('limit',30)
    if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=100: return {'ok':False,'error':'invalid limit'}
    try:
        r=httpx.get(kit.market+'/api/catalog',timeout=20); r.raise_for_status(); data=r.json()
        if isinstance(data,dict): data=data.get('catalog',data.get('items'))
        if not isinstance(data,list): raise ValueError()
        hits=[x for x in data if isinstance(x,dict) and isinstance(x.get('name'),str) and any(t.casefold() in x['name'].casefold() for t in terms)]
        return {'ok':True,'count':len(hits),'items':hits[:limit]}
    except Exception: return {'ok':False,'error':'catalog unavailable or invalid'}
