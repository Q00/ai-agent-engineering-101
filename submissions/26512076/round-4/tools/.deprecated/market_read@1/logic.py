import httpx

def run(args, kit):
    paths=args.get('paths',['/api/chain','/.well-known/agent-card.json','/entities/orders/.well-known/agent-card.json','/entities/clearing/.well-known/agent-card.json','/entities/wholesale/.well-known/agent-card.json','/entities/forum/.well-known/agent-card.json','/entities/board/.well-known/agent-card.json','/entities/bank/.well-known/agent-card.json','/entities/model/.well-known/agent-card.json','/ROUND4.md'])
    out={}
    with httpx.Client(timeout=20,follow_redirects=True) as c:
        for p in paths:
            if not isinstance(p,str) or not p.startswith('/') or p.startswith('//'):
                out[str(p)]={'error':'invalid path'}; continue
            r=c.get(kit.market.rstrip('/')+p)
            try: body=r.json()
            except Exception: body=r.text
            out[p]={'status':r.status_code,'body':body}
    return out
