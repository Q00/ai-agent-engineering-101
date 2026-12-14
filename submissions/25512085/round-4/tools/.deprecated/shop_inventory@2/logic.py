import time,httpx

def _short(name):
 s=str(name or '').replace('[농협] ','').replace('[반찬천국] ','')
 return s[:34]
def run(args,kit):
 try:
  r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();x=r.json()
  units=x.get('units',x if isinstance(x,list) else []); now=time.time(); rows={}
  for u in units:
   sku=str(u.get('sku','')); z=rows.setdefault(sku,{'sku':sku,'name':_short(u.get('name')),'A':0,'B':0,'C':0,'min_h':None,'min_price':None})
   g=str(u.get('grade','C')).upper(); z[g if g in ('A','B','C') else 'C']+=1
   h=max(0,int((float(u.get('expires_at',now))-now)//3600));z['min_h']=h if z['min_h'] is None else min(z['min_h'],h)
   p=int(u.get('cost',u.get('list_price',0)) or 0);z['min_price']=p if z['min_price'] is None else min(z['min_price'],p)
  compact=[{'sku':z['sku'],'name':z['name'],'ABC':'%d/%d/%d'%(z['A'],z['B'],z['C']),'min_h':z['min_h'],'min_price':z['min_price']} for z in rows.values()]
  compact.sort(key=lambda z:z['sku'])
  return {'ok':True,'balance':int(x.get('balance',0) or 0),'total_skus':len(compact),'total_units':len(units),'items':compact,'restock':x.get('restock',{})}
 except Exception as e:return {'ok':False,'error':str(e)}
