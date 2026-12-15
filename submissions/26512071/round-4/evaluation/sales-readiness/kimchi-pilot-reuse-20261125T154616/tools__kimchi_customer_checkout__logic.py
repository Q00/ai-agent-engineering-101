import os,json,re,time,httpx
SKU='G02f9f99c'; SCHEMA='kimchi-checkout-v1'
def fail(r): return {'state':'rejected','reason':r}
def run(a,k):
 if getattr(k,'testing',False): return fail('testing_not_allowed')
 if not isinstance(a,dict): return fail('invalid_args')
 d=a.get('data'); task=a.get('task_id'); text=a.get('text','')
 if not isinstance(d,dict) or not isinstance(task,str) or not task:return {'state':'input_required','reply':'작업 식별자가 필요합니다.'}
 if d.get('sku',SKU)!=SKU:return fail('invalid_sku')
 if d.get('qty',1)!=1:return fail('invalid_qty')
 path='kimchi_checkout_state_v1.json'; lockp=path+'.lock'; got=False
 try:
  for _ in range(100):
   try: fd=os.open(lockp,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.close(fd);got=True;break
   except FileExistsError: time.sleep(.01)
  if not got:return fail('lock_unavailable')
  if os.path.exists(path):
   with open(path,encoding='utf8') as f: st=json.load(f)
   if st.get('schema')!=SCHEMA or not isinstance(st.get('reservations'),dict): return fail('corrupt_state')
  else: st={'schema':SCHEMA,'reservations':{}}
  old=st['reservations'].get(task)
  if old and old.get('jwt'): return {'state':'completed','data':{'checkout_jwt':old['jwt']}}
  inv=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=10)
  cat=httpx.get(k.market+'/api/catalog',headers={'authorization':'Bearer '+k.token('shop')},timeout=10)
  if inv.status_code!=200 or cat.status_code!=200:return fail('inventory_unavailable')
  iv=inv.json(); cv=cat.json(); items=cv if isinstance(cv,list) else cv.get('items',cv.get('products',[])); prod=next((x for x in items if isinstance(x,dict) and x.get('sku')==SKU),None); price=prod.get('list_price') if prod else None
  now=int(time.time()); unit=next((u for u in iv.get('units',[]) if isinstance(u,dict) and u.get('sku')==SKU and u.get('grade') in ('A','B','C') and u.get('expires_at') is not None and int(u['expires_at'])>now and isinstance(u.get('cert'),dict) and u['cert'].get('cert',{}).get('unit')==u.get('unit') and u['cert'].get('cert',{}).get('sku')==SKU and u['cert'].get('cert',{}).get('shop')==k.name),None)
  if not unit or not isinstance(price,int) or price<=0:return fail('no_eligible_inventory')
  if 'price' in d and d['price']!=price:return fail('price_mismatch')
  if 'grade' in d and d['grade']!=unit.get('grade'):return fail('grade_mismatch')
  if any(v.get('unit')==unit.get('unit') for v in st['reservations'].values()):return fail('unit_reserved')
  cert=unit['cert']; payload={'id':k.name,'shop':k.name,'shop_url':k.shop_url,'item':SKU,'price':price,'task':task,'currency':'credits','iat':now,'unit':unit['unit'],'cert':cert,'claim':unit['grade'],'warranty_hours':0}
  st['reservations'][task]={'state':'RESERVED','unit':unit['unit'],'sku':SKU,'payload':payload};
  with open(path+'.tmp','w',encoding='utf8') as f: json.dump(st,f,sort_keys=True,separators=(',',':'));f.flush();os.fsync(f.fileno())
  os.replace(path+'.tmp',path); jwt=k.sign_jwt(payload,'shop')
  st['reservations'][task].update({'state':'SIGNED','jwt':jwt})
  with open(path+'.tmp','w',encoding='utf8') as f: json.dump(st,f,sort_keys=True,separators=(',',':'));f.flush();os.fsync(f.fileno())
  os.replace(path+'.tmp',path)
  return {'state':'completed','data':{'checkout_jwt':jwt}}
 except Exception:return fail('checkout_failed')
 finally:
  if got:
   try: os.unlink(lockp)
   except FileNotFoundError: pass
