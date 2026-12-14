import httpx,json,re

def run(args,kit):
 out={}
 for path in ['/api/restock','/.well-known/agent-card.json','/entities/board/.well-known/agent-card.json','/ROUND4.md']:
  r=httpx.get(kit.market+path,timeout=8);text=r.text
  if path.endswith('.md'):out[path]=[x for x in text.splitlines() if re.search(r'round.{0,30}(end|time|until)|ends_at|end.{0,20}round',x,re.I)][:25]
  else:out[path]=r.json()
 try:
  with open('reservations.json') as f:out['reservations']=json.load(f)
 except FileNotFoundError:out['reservations']={}
 return out
