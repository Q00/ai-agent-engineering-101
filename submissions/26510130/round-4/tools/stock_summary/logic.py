import httpx,time

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; now=time.time()
 r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=25); r.raise_for_status(); d=r.json(); g={}
 for u in d.get('units',[]):
  k=u['sku']; x=g.setdefault(k,{'name':u['name'],'count':0,'cost':0,'grades':{},'min_hours':None,'fresh':0,'fresh_cost':0,'fresh_units':[]}); x['count']+=1; x['cost']+=u['cost']; x['grades'][u['grade']]=x['grades'].get(u['grade'],0)+1
  expiry=u.get('expires_at'); hours=(expiry-now)/3600 if expiry is not None else None
  if hours is not None:x['min_hours']=round(min(x['min_hours'],hours) if x['min_hours'] is not None else hours,1)
  if u['grade'] in ('A','B') and (hours is None or hours>=24):
   x['fresh']+=1; x['fresh_cost']+=u['cost']; x['fresh_units'].append({'grade':u['grade'],'hours':round(hours,1) if hours is not None else None,'cost':u['cost']})
 return {'balance':d.get('balance'),'storage_due':d.get('storage_due_with_next_lot'),'total_cost':sum(x['cost'] for x in g.values()),'fresh_cost':sum(x['fresh_cost'] for x in g.values()),'items':g}
