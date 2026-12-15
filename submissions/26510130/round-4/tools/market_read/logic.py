import httpx

def run(args, kit):
    paths=args.get('paths',['/ROUND4.md','/.well-known/agent-card.json']+[f'/entities/{x}/.well-known/agent-card.json' for x in ['orders','clearing','wholesale','forum','board','bank','model']])
    out={}
    with httpx.Client(timeout=20,follow_redirects=True) as c:
        for p in paths:
            if not p.startswith('/') or p.startswith('//'): continue
            r=c.get(kit.market.rstrip('/')+p)
            out[p]={'status':r.status_code,'body':r.text}
    return out