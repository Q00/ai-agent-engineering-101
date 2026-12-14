import httpx, json

def run(args, kit):
    paths=args.get('paths',['/api/chain'])
    out={}
    with httpx.Client(timeout=20,follow_redirects=True) as c:
        for p in paths:
            if not isinstance(p,str) or not p.startswith('/') or p.startswith('//'):
                out[str(p)]={'error':'invalid path'}; continue
            r=c.get(kit.market.rstrip('/')+p)
            try: body=r.json()
            except Exception: body=r.text
            out[p]={'status':r.status_code,'body':body}
    return json.dumps(out,ensure_ascii=True)
