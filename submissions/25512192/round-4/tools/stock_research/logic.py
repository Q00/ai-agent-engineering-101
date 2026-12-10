import httpx,time
from collections import Counter
def run(args,kit):
 q=str(args.get('query','')).lower();c=httpx.Client(timeout=40)
 inv=c.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});inv.raise_for_status();units=inv.json().get('units',[])
 r=c.get(kit.market+'/api/catalog');r.raise_for_status();data=r.json();items=data if isinstance(data,list) else data.get('items',data.get('catalog',[]))
 found=[x for x in items if q and q in str(x.get('name','')).lower()][:40]
 return {'inventory':dict(Counter(u.get('sku','')+' '+u.get('name','') for u in units)),'matches':found}
