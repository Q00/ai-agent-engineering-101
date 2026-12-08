import httpx,json,re

def run(args,kit):
 out={}
 for path in ['/api/restock','/entities/board/.well-known/agent-card.json','/ROUND4.md']:
  r=httpx.get(kit.market+path,timeout=8)
  if path.endswith('.md'):out['round_lines']=[x[:500] for x in r.text.splitlines() if re.search(r'round.{0,30}(end|time|until)|ends_at|end.{0,20}round',x,re.I)][:15]
  elif path=='/api/restock':out['restock']=r.json()
  else:out['board_skills']=r.json().get('skills',[])
 try:
  with open('reservations.json') as f:out['reservations']=json.load(f)
 except FileNotFoundError:out['reservations']={}
 return out
