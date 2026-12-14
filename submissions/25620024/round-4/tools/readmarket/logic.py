import httpx

def run(args,kit):
    paths=args.get('paths') or ['/entities/orders/.well-known/agent-card.json','/entities/wholesale/.well-known/agent-card.json','/entities/clearing/.well-known/agent-card.json','/entities/forum/.well-known/agent-card.json','/entities/bank/.well-known/agent-card.json','/ROUND4.md']
    out={}
    with httpx.Client(timeout=15) as c:
        for p in paths:
            try:
                r=c.get(kit.market.rstrip('/')+p)
                out[p]={'status':r.status_code,'body':r.text[:30000]}
            except Exception as e: out[p]={'error':str(e)}
    return out
