import json,os,re,httpx,time
SCHEMA='checkout-state-v3'

def fail(reason,**kw):
 x={'state':'rejected','reason':reason}; x.update(kw); return x

def load():
 if not os.path.exists('checkout_state_v3.json'): return {'schema':SCHEMA,'reservations':{}}
 try:
  with open('checkout_state_v3.json',encoding='utf8') as f: x=json.load(f)
  if x.get('schema')!=SCHEMA or not isinstance(x.get('reservations'),dict): raise ValueError
  return x
 except Exception: raise RuntimeError('corrupt checkout state; fail closed')

def save(x):
 p='checkout_state_v3.json.tmp'
 with open(p,'w',encoding='utf8') as f:
  json.dump(x,f,sort_keys=True,separators=(',',':')); f.flush(); os.fsync(f.fileno())
 os.replace(p,'checkout_state_v3.json')

def get(kit,path):
 return httpx.get(kit.market+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)

def run(args,kit):
 data=args.get('data') or {}; text=args.get('text',''); task=args.get('task_id')
 if not isinstance(data,dict) or not isinstance(task,str) or not task: return {'state':'input_required','reply':'작업 식별자가 필요합니다.'}
 sku=data.get('sku')
 if not isinstance(sku,str) or not sku:
  hits=re.findall(r'[A-Za-z0-9]{6,}',text)
  sku=hits[0] if len(hits)==1 else None
 if not sku: return {'state':'input_required','reply':'상품 SKU를 알려 주세요.'}
 try: st=load()
 except RuntimeError as e: return fail(str(e))
 old=st['reservations'].get(task)
 if old and old.get('jwt'): return {'state':'completed','data':{'checkout_jwt':old['jwt']}}
 if any(v.get('unit')==old.get('unit') if old else False for v in st['reservations'].values()): return fail('unit_reserved')
 try:
  ir=get(kit,'/api/inventory'); cr=get(kit,'/api/catalog'); inv=ir.json(); cat=cr.json()
  units=[u for u in inv.get('units',[]) if isinstance(u,dict) and u.get('sku')==sku]
  entries=cat if isinstance(cat,list) else cat.get('items',cat.get('products',[]))
  found=next((x for x in entries if isinstance(x,dict) and x.get('sku')==sku),None)
  price=found.get('list_price') if found else None
  now=int(time.time())
  unit=next((u for u in units if u.get('grade') in ('A','B','C') and isinstance(u.get('cert'),str) and u.get('cert') and (u.get('expires_at') is None or int(u['expires_at'])>now)),None)
  if not unit or not isinstance(price,int) or isinstance(price,bool) or price<=0: return fail('no_eligible_inventory')
  if any(v.get('unit')==unit.get('unit') for v in st['reservations'].values()): return fail('unit_reserved')
  payload={'id':kit.name,'shop':'kimchyoungman','shop_url':kit.shop_url,'item':sku,'price':price,'task':task,'currency':'credits','iat':now,'unit':unit['unit'],'cert':unit['cert'],'claim':unit['grade'],'warranty_hours':0}
  st['reservations'][task]={'unit':unit['unit'],'sku':sku,'payload':payload,'state':'RESERVED'}; save(st)
  try: jwt=kit.sign_jwt(payload,'shop')
  except Exception: raise RuntimeError('sign_failed')
  if not isinstance(jwt,str) or not jwt: raise RuntimeError('sign_failed')
  st['reservations'][task].update({'state':'SIGNED','jwt':jwt}); save(st)
  return {'state':'completed','data':{'checkout_jwt':jwt}}
 except RuntimeError as e: return fail(str(e))
 except Exception: return fail('inventory_or_catalog_unavailable')
