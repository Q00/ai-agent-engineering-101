import httpx

def pick(data,name):
 if not isinstance(data,dict) or not isinstance(data.get('shops'),list): return {'error':'invalid_response'}
 return {'found':[x for x in data['shops'] if isinstance(x,dict) and x.get('name')==name]}

def run(a,kit):
 out={}
 with httpx.Client(timeout=10,follow_redirects=False) as c:
  for path in ['/api/board','/api/shops']:
   try:
    r=c.get(kit.market.rstrip('/')+path); out[path]={'status':r.status_code,'match':pick(r.json(),kit.name) if r.status_code==200 else None}
   except Exception as e: out[path]={'error':type(e).__name__}
  try:
   r=c.get(kit.shop_url.rstrip('/')+'/.well-known/agent-card.json'); out['card']={'status':r.status_code}
  except Exception as e: out['card']={'error':type(e).__name__}
 return out