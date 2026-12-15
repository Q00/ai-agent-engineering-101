import httpx

def run(args, kit):
    paths=args.get('paths') or []
    query=args.get('query') or {}
    out={}
    try:
        token=kit.token('shop')
        headers={'authorization':'Bearer '+token}
    except Exception as e:
        return {'error':'auth','detail':str(e)}
    for p in paths:
        try:
            r=httpx.get(kit.market.rstrip('/')+p,headers=headers,params=query,timeout=20)
            try: body=r.json()
            except Exception: body=r.text[:20000]
            out[p]={'status':r.status_code,'body':body}
        except Exception as e:
            out[p]={'error':type(e).__name__,'detail':str(e)}
    return out
