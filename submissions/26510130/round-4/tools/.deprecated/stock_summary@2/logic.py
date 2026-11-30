import httpx,time,collections

def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; now=time.time(); r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=25); r.raise_for_status(); d=r.json(); g={}
 for u in d.get('units',[]):
  k=u['sku']; x=g.setdefault(k,{'name':u['name'],'count':0,'cost':0,'grades':{},'min_hours':9999}); x['count']+=1; x['cost']+=u['cost']; x['grades'][u['grade']]=x['grades'].get(u['grade'],0)+1; x['min_hours']=round(min(x['min_hours'],(u.get('expires_at',now)-now)/3600),1)
 l=httpx.get(kit.market+'/api/ledger',headers=h,timeout=30); l.raise_for_status(); entries=l.json(); recent=[e for e in entries if e.get('ts',0)>=now-86400]; kinds=collections.Counter(e.get('kind') for e in recent); samples={}
 for e in recent:
  if e.get('kind') not in samples: samples[e.get('kind')]=e.get('data')
 own=[e for e in recent if kit.name in str(e.get('data',{})) and e.get('kind') not in ('join','supply')][-15:]
 return {'balance':d.get('balance'),'storage_due':d.get('storage_due_with_next_lot'),'total_cost':sum(x['cost'] for x in g.values()),'items':g,'recent_kinds':dict(kinds),'samples':samples,'own_recent':own}
