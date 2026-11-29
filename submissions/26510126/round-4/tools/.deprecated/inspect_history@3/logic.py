import httpx
def run(args,kit):
 r=httpx.get(kit.market+'/entities/clearing/.well-known/agent-card.json',timeout=10); return r.json()
