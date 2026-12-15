import httpx,json
def run(args,kit):
    base=kit.market
    name=args.get('name') or ''
    urlpart=args.get('url') or ''
    items=args.get('items') or ['shops']
    out={}
    with httpx.Client(timeout=30) as c:
        for it in items:
            tries=[f'{base}/api/{it}',f'{base}/api/board/{it}',f'{base}/{it}',f'{base}/.well-known/{it}.json']
            got=None
            for u in tries:
                try:
                    r=c.get(u)
                    if r.status_code==200 and r.headers.get('content-type','').startswith('application/json'):
                        got=r.json();got['_url']=u;break
                except Exception as e:
                    pass
            out[it]=got
    res={'raw_keys':{k:(list(v.keys()) if isinstance(v,dict) else type(v).__name__) for k,v in out.items()}}
    found=[]
    def walk(o,path=''):
        if isinstance(o,dict):
            s=json.dumps(o,ensure_ascii=False)
            nm=str(o.get('name',''))
            uu=str(o.get('url',''))+str(o.get('card','') or '')
            if (name and name in nm) or (urlpart and urlpart in uu):
                found.append({'path':path,'name':nm,'url':o.get('url'),'card':o.get('card'),'roles':o.get('roles'),'keys':list(o.keys())})
            for k,v in o.items():walk(v,path+'/'+str(k))
        elif isinstance(o,list):
            for i,v in enumerate(o):walk(v,path+f'[{i}]')
    walk(out)
    res['found']=found[:20]
    return res
