import httpx,time,collections

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; now=time.time()
 if args.get('probe'):
  out={}
  for p in ['/api/ledger','/api/ledger?limit=100000','/api/ledger?after=1000','/api/ledger?offset=1000','/api/ledger?since=1795918326']:
   r=httpx.get(kit.market+p,headers=h,timeout=25); x=r.json(); out[p]={'status':r.status_code,'length':len(x),'first':x[0] if x else None,'last':x[-1] if x else None} if isinstance(x,list) else x
  return out
 r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=25); r.raise_for_status(); d=r.json(); g={}
 for u in d.get('units',[]):
  k=u['sku']; x=g.setdefault(k,{'name':u['name'],'count':0,'cost':0,'grades':{},'min_hours':9999}); x['count']+=1; x['cost']+=u['cost']; x['grades'][u['grade']]=x['grades'].get(u['grade'],0)+1; x['min_hours']=round(min(x['min_hours'],(u.get('expires_at',now)-now)/3600),1)
 return {'balance':d.get('balance'),'storage_due':d.get('storage_due_with_next_lot'),'total_cost':sum(x['cost'] for x in g.values()),'items':g}
