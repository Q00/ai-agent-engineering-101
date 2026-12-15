import httpx,time
def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=25); r.raise_for_status(); data=r.json(); now=time.time(); groups={}; big=[]
 for u in data.get('units',[]):
  sku=u['sku']; cost=int(u.get('cost',0) or 0); grade=u.get('grade'); exp=u.get('expires_at'); hours=(float(exp)-now)/3600 if exp is not None else None
  x=groups.setdefault(sku,{'name':u.get('name'),'count':0,'cost':0,'grades':{},'min_hours':None,'fresh':0,'fresh_cost':0,'fresh_units':[],'big_units':0,'big_cost':0}); x['count']+=1; x['cost']+=cost; x['grades'][grade]=x['grades'].get(grade,0)+1
  if hours is not None: x['min_hours']=round(min(x['min_hours'],hours) if x['min_hours'] is not None else hours,1)
  if cost>=60000:
   x['big_units']+=1; x['big_cost']+=cost; big.append({'sku':sku,'name':u.get('name'),'grade':grade,'cost':cost,'hours':round(hours,1) if hours is not None else None})
  elif grade in ('A','B') and (hours is None or hours>=24):
   x['fresh']+=1; x['fresh_cost']+=cost; x['fresh_units'].append({'grade':grade,'hours':round(hours,1) if hours is not None else None,'cost':cost})
 sku=args.get('sku'); return {'balance':data.get('balance'),'storage_due':data.get('storage_due_with_next_lot'),'total_cost':sum(x['cost'] for x in groups.values()),'fresh_cost':sum(x['fresh_cost'] for x in groups.values()),'big_cost':sum(x['cost'] for x in big),'big_units':big,'items':({sku:groups[sku]} if sku in groups else {}) if sku else groups}
