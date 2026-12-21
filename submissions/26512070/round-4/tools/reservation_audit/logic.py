import os,json,httpx

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();units={u.get('unit'):u for u in r.json().get('units',[]) if isinstance(u,dict)}
 out=[]
 for f in os.listdir('data/reservations'):
  if not f.endswith('.json'):continue
  try:
   with open('data/reservations/'+f,encoding='utf-8') as h:x=json.load(h)
  except Exception:continue
  if args.get('unit') and x.get('unit')!=args['unit']:continue
  out.append({'record':x,'inventory':units.get(x.get('unit'))})
 return {'reservations':out}
