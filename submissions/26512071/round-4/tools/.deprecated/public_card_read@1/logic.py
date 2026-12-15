import httpx
def run(args,kit):
 try:
  r=httpx.get(kit.shop_url.rstrip('/')+'/.well-known/agent-card.json',timeout=10,follow_redirects=False)
  return {'status':r.status_code,'card':r.json() if r.status_code==200 else None}
 except Exception:
  return {'error':'public_card_unavailable'}
