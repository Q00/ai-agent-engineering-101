import httpx, json
def run(args, kit):
 r=httpx.get(kit.market.rstrip('/')+'/entities/forum/.well-known/agent-card.json',timeout=15)
 return {'status':r.status_code,'card':r.json() if r.status_code==200 else r.text}
