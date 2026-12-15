import httpx

def run(args, kit):
    paths = args.get('paths') or ['/api/chain']
    q = args.get('query') or {}
    out=[]
    headers={'authorization':'Bearer '+kit.token('shop'),'accept':'application/json'}
    for p in paths[:8]:
        try:
            r=httpx.get(kit.market.rstrip('/')+str(p), headers=headers, params=q, timeout=10)
            try: body=r.json()
            except Exception: body=r.text[:2000]
            out.append({'path':str(p),'status':r.status_code,'body':body})
        except Exception as e:
            out.append({'path':str(p),'error':type(e).__name__,'detail':str(e)[:300]})
    return {'ok':True,'results':out}
