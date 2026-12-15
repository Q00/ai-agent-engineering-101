import httpx
def run(args,kit):
    base=kit.market
    items=args.get('items') or ['shops']
    name=args.get('name') or ''
    urlp=args.get('url') or ''
    pk=args.get('pubkey') or ''
    out={}
    with httpx.Client(timeout=30) as c:
        for it in items:
            try:
                r=c.get(f'{base}/api/{it}')
                j=r.json() if r.status_code==200 else None
            except Exception as e:
                j={'error':str(e)}
            rows=j.get(it) if isinstance(j,dict) else None
            if rows is None:
                for k in ('items','agents','data'):
                    if isinstance(j,dict) and isinstance(j.get(k),list):rows=j[k];break
            rows=rows or []
            out[it]={'count':len(rows)}
            if args.get('list'):
                out[it]['rows']=[{'name':x.get('name'),'url':x.get('url'),'pubkey':x.get('pubkey'),'skus':(len(x.get('stock') or {}) if isinstance(x.get('stock'),dict) else None),'roles':x.get('roles')} for x in rows if isinstance(x,dict)]
            else:
                hit=[]
                for x in rows:
                    if not isinstance(x,dict):continue
                    s=(str(x.get('name',''))+' '+str(x.get('url',''))+' '+str(x.get('pubkey','')))
                    if (not name and not urlp and not pk) or (name and name in s) or (urlp and urlp in s) or (pk and pk.lower() in s.lower()):
                        hit.append(x)
                out[it]['found']=hit[:10]
    return out
