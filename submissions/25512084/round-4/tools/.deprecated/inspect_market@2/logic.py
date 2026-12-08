import httpx

def run(args, kit):
    base=kit.market.rstrip('/')
    paths={'directory':'/.well-known/agent-card.json','rules':'/ROUND4.md','orders':'/entities/orders/.well-known/agent-card.json','clearing':'/entities/clearing/.well-known/agent-card.json','wholesale':'/entities/wholesale/.well-known/agent-card.json','forum':'/entities/forum/.well-known/agent-card.json','board':'/entities/board/.well-known/agent-card.json','bank':'/entities/bank/.well-known/agent-card.json','model':'/entities/model/.well-known/agent-card.json'}
    items=args.get('items',list(paths))
    out={}
    with httpx.Client(timeout=20,follow_redirects=True) as c:
      for name in items:
        if name not in paths: continue
        try:
          r=c.get(base+paths[name]); out[name]={'status':r.status_code,'body':r.text}
        except Exception as e: out[name]={'error':str(e)}
    return out
