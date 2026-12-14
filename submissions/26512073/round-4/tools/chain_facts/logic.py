import httpx
def run(args,kit):
 r=httpx.get(kit.market.rstrip('/')+'/api/chain',timeout=6)
 r.raise_for_status()
 return r.json()
