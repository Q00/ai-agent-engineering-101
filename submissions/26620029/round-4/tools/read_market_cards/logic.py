import httpx

def run(args,kit):
    paths=args.get('paths') or ['/entities/clearing/.well-known/agent-card.json','/entities/orders/.well-known/agent-card.json','/entities/wholesale/.well-known/agent-card.json','/ROUND4.md']
    out={}
    for p in paths:
        r=httpx.get(kit.market+p,timeout=20)
        out[p]={'status':r.status_code,'text':r.text[:12000]}
    return out
