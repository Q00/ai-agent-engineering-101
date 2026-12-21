import time,httpx

def run(args,kit):
 if kit.testing: b=args.get('_inventory',{'units':[]})
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();b=r.json()
 units=b.get('units',[]);now=time.time();groups={}
 for u in units:
  k=str(u.get('sku'))+'/'+str(u.get('grade'));g=groups.setdefault(k,{'name':u.get('name'),'count':0,'min_expiry':None,'cost_min':None,'cost_max':None})
  g['count']+=1;e=u.get('expires_at');c=u.get('cost')
  if isinstance(e,(int,float)):g['min_expiry']=min(g['min_expiry'],e) if g['min_expiry'] is not None else e
  if isinstance(c,(int,float)):g['cost_min']=min(g['cost_min'],c) if g['cost_min'] is not None else c;g['cost_max']=max(g['cost_max'],c) if g['cost_max'] is not None else c
 starts=[u['supplied_at'] for u in units if isinstance(u.get('supplied_at'),(int,float))]
 return {'count':len(units),'oldest_supplied_at':min(starts) if starts else None,'oldest_hours':round((now-min(starts))/3600,2) if starts else None,'balance':b.get('balance'),'groups':groups}
