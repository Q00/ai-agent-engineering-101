import httpx,time,collections
def run(args,kit):
 h={'authorization':'Bearer '+kit.token('shop')}; r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20); r.raise_for_status(); d=r.json(); now=time.time(); g={}
 for u in d.get('units',[]):
  k=u['sku']; x=g.setdefault(k,{'name':u['name'],'count':0,'cost':0,'grades':{},'min_hours':9999}); x['count']+=1; x['cost']+=u['cost']; x['grades'][u['grade']]=x['grades'].get(u['grade'],0)+1; x['min_hours']=round(min(x['min_hours'],(u.get('expires_at',now)-now)/3600),1)
 return {'balance':d['balance'],'restock':d.get('restock'),'storage_due':d.get('storage_due_with_next_lot'),'total_cost':sum(x['cost'] for x in g.values()),'items':g}
