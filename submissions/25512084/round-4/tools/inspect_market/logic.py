import httpx

def run(args, kit):
    base=kit.market.rstrip('/')
    paths={'orders':'/entities/orders/.well-known/agent-card.json','clearing':'/entities/clearing/.well-known/agent-card.json','wholesale':'/entities/wholesale/.well-known/agent-card.json','bank':'/entities/bank/.well-known/agent-card.json','forum':'/entities/forum/.well-known/agent-card.json','board':'/entities/board/.well-known/agent-card.json','model':'/entities/model/.well-known/agent-card.json'}
    out={}
    with httpx.Client(timeout=20) as c:
      for k in args.get('items',list(paths)):
        if k not in paths: continue
        try:
          r=c.get(base+paths[k]); data=r.json()
          out[k]={'status':r.status_code,'name':data.get('name'),'description':data.get('description'),'skills':data.get('skills',[])}
        except Exception as e: out[k]={'error':str(e)}
    return out
