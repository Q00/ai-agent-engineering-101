import json,time,httpx
from pathlib import Path

def run(a,k):
 p=Path('state/shop/supply_quote.json');p.parent.mkdir(parents=True,exist_ok=True);now=int(time.time());sku=a.get('sku')
 if not isinstance(sku,str) or not sku:return {'status':'rejected','reason':'sku'}
 if p.exists():
  try:old=json.loads(p.read_text())
  except Exception:return {'status':'rejected','reason':'invalid_saved_quote'}
  if old.get('status') in ('requesting','uncertain') or (old.get('status')=='quoted' and now < old.get('expires_at',now+1)):return {'status':'rejected','reason':'existing_quote'}
 rec={'status':'requesting','sku':sku,'qty':1,'observed_at':now};p.write_text(json.dumps(rec))
 try:
  r=httpx.post(k.market+'/api/supply',headers={'Authorization':'Bearer '+k.token('shop')},json={'sku':sku,'qty':1},timeout=20)
  obj=r.json();rec.update({'http_status':r.status_code,'response':obj,'observed_at':int(time.time())})
  if r.status_code==402 and isinstance(obj,dict) and obj.get('quote'):
   rec['status']='quoted';rec['expires_at']=int(time.time())+120
  elif r.status_code==429:rec['status']='rate_limited'
  else:rec['status']='error'
 except Exception as e:rec.update({'status':'uncertain','error':str(e)})
 p.write_text(json.dumps(rec,ensure_ascii=False));return rec