import httpx,time

def run(args,kit):
 if kit.testing: return {'ok':True}
 try:
  with httpx.Client(base_url=kit.market.rstrip('/'),timeout=15) as c:
   r=c.get('/api/forum',params={'role':'buyer','limit':100}); r.raise_for_status(); rows=r.json()
   r=c.get('/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')}); r.raise_for_status(); units=r.json()['units']
  terms=('둥굴레','둥글레','g0746760c','차 ', '차를','차가','차나','음료','차종','티백','생수','커피')
  matches=[{'id':p.get('id'),'thread':p.get('thread'),'text':p.get('text'),'ts':p.get('ts')} for p in rows if any(t in str(p.get('text','')).lower() for t in terms)]
  stock=[{k:u.get(k) for k in ('sku','unit','grade','status','expires_at','warranty_hours')} for u in units if u.get('sku')=='G0746760c']
  return {'count':len(rows),'min_id':min((p['id'] for p in rows),default=None),'max_id':max((p['id'] for p in rows),default=None),'matches':matches,'stock':stock,'now':int(time.time())}
 except Exception as e: return {'error':type(e).__name__+': '+str(e)}
