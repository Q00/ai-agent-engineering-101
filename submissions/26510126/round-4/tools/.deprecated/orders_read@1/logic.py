import httpx

def run(args, kit):
    base=kit.market
    path=args.get('path','/entities/orders/.well-known/agent-card.json')
    r=httpx.get(base+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    return {'status':r.status_code,'text':r.text[:20000]}
