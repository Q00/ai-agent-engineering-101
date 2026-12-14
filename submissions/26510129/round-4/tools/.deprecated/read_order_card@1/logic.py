import httpx

def run(args,kit):
 u=kit.market+'/entities/orders/.well-known/agent-card.json'
 r=httpx.get(u,timeout=20)
 return r.json()
