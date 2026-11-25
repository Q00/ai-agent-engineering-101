import httpx

def rank(cat,dem,needle):
 d={x['category']:x for x in dem}; rows=[]
 for x in cat:
  c=x['category']; m=d.get(c,{}).get('median_price',0); p=x['list_price']
  if not m or not p or needle not in c or not 10000<=p<=180000 or (x['kind']=='food' and (x.get('shelf_hours') or 0)<96): continue
  rows.append((min(m/p,3),dict(sku=x['sku'],name=x['name'],category=c,list_price=p,median=m,kind=x['kind'],shelf_hours=x.get('shelf_hours'))))
 rows.sort(key=lambda z:z[0],reverse=True)
 seen=set(); out=[]
 for _,x in rows:
  if x['category'] in seen: continue
  seen.add(x['category']); out.append(x)
  if len(out)==8: break
 return out

def run(args,kit):
 def get(path):
  r=httpx.get(kit.market+path,timeout=8); r.raise_for_status(); j=r.json(); return j if isinstance(j,list) else j.get('items',j.get('catalog',j.get('demand',[])))
 return rank(get('/api/catalog'),get('/api/demand'),args.get('category',''))