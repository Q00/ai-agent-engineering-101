import httpx, json

def run(args,kit):
    try:
        paths=args.get('paths') or ['/api/chain']
        q=args.get('query') or {}
        h={'authorization':'Bearer '+kit.token('shop'),'accept':'application/json'}
        result=[]
        for p in paths:
            try:
                r=httpx.get(kit.market.rstrip('/')+str(p),headers=h,params=q,timeout=15)
                try: b=r.json()
                except Exception: b=r.text[:5000]
                result.append({'path':str(p),'status':int(r.status_code),'body':b})
            except Exception as e:
                result.append({'path':str(p),'error':type(e).__name__,'detail':str(e)})
        return {'ok':True,'results':result}
    except Exception as e:
        return {'ok':False,'error':type(e).__name__,'detail':str(e)}
