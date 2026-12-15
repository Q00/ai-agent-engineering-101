import os,json,time,math,httpx
SKU='G02f9f99c';SCHEMA='kimchi-checkout-v1'
def fail(r):return {'state':'rejected','reason':r}
def run(a,k):
 if getattr(k,'testing',False):return fail('testing_not_allowed')
 if not isinstance(a,dict):return fail('invalid_args')
 d=a.get('data');task=a.get('task_id')
 if not isinstance(d,dict) or not isinstance(task,str) or not task:return {'state':'input_required','reply':'작업 식별자가 필요합니다.'}
 if d.get('sku',SKU)!=SKU or type(d.get('qty',1)) is not int or d.get('qty',1)!=1:return fail('invalid_sku_or_qty')
 if 'use_within_hours' in d:
  life=d['use_within_hours']
  if isinstance(life,bool) or not isinstance(life,(int,float)) or not math.isfinite(life) or life<=0:return fail('invalid_use_within_hours')
 else:life=None
 path='kimchi_checkout_state_v1.json';lock=path+'.lock';got=False
 try:
  for _ in range(100):
   try:f=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.close(f);got=True;break
   except FileExistsError:time.sleep(.01)
  if not got:return fail('lock_unavailable')
  if os.path.exists(path):
   with open(path,encoding='utf8') as f:st=json.load(f)
   if st.get('schema')!=SCHEMA or not isinstance(st.get('reservations'),dict):return fail('corrupt_state')
  else:st={'schema':SCHEMA,'reservations':{}}
  inv=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=10);cat=httpx.get(k.market+'/api/catalog',headers={'authorization':'Bearer '+k.token('shop')},timeout=10)
  if inv.status_code!=200 or cat.status_code!=200:return fail('inventory_unavailable')
  iv=inv.json();cv=cat.json();items=cv if isinstance(cv,list) else cv.get('items',cv.get('products',[]));p=next((x for x in items if isinstance(x,dict) and x.get('sku')==SKU),None);price=p.get('list_price') if p else None;now=int(time.time())
  u=next((x for x in iv.get('units',[]) if isinstance(x,dict) and x.get('sku')==SKU and x.get('grade') in ('A','B','C') and isinstance(x.get('expires_at'),(int,float)) and x['expires_at']>now and isinstance(x.get('cert'),dict) and isinstance(x['cert'].get('cert'),dict) and isinstance(x['cert'].get('sig'),str) and bool(x['cert'].get('sig')) and x['cert']['cert'].get('unit')==x.get('unit') and x['cert']['cert'].get('sku')==SKU and x['cert']['cert'].get('shop')==k.name),None)
  if not u or not isinstance(price,int) or isinstance(price,bool) or price<=0:return fail('no_eligible_inventory')
  if life is not None and life*3600>u['expires_at']-now:return fail('invalid_use_within_hours')
  if 'price' in d and d['price']!=price:return fail('price_mismatch')
  if 'claim' in d and d['claim']!=u['grade']:return fail('claim_mismatch')
  if 'grade' in d and d['grade']!=u['grade']:return fail('grade_mismatch')
  old=st['reservations'].get(task)
  if old and old.get('jwt'):
   q=old.get('payload',{})
   if old.get('unit')!=u['unit'] or q.get('price')!=price or q.get('claim')!=u['grade'] or q.get('cert')!=u['cert']:return fail('task_terms_mismatch')
   return {'state':'completed','data':{'checkout_jwt':old['jwt']}}
  if any(v.get('unit')==u['unit'] for v in st['reservations'].values()):return fail('unit_reserved')
  payload={'id':k.name,'shop':k.name,'shop_url':k.shop_url,'item':SKU,'price':price,'task':task,'currency':'credits','iat':now,'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':0,'private':True};st['reservations'][task]={'state':'RESERVED','unit':u['unit'],'sku':SKU,'payload':payload}
  with open(path+'.tmp','w',encoding='utf8') as f:json.dump(st,f,sort_keys=True,separators=(',',':'));f.flush();os.fsync(f.fileno())
  os.replace(path+'.tmp',path);jwt=k.sign_jwt(payload,'shop')
  if not isinstance(jwt,str) or not jwt:raise RuntimeError('sign_failed')
  st['reservations'][task].update({'state':'SIGNED','jwt':jwt})
  with open(path+'.tmp','w',encoding='utf8') as f:json.dump(st,f,sort_keys=True,separators=(',',':'));f.flush();os.fsync(f.fileno())
  os.replace(path+'.tmp',path);return {'state':'completed','data':{'checkout_jwt':jwt}}
 except RuntimeError as e:return fail(str(e))
 except Exception:return fail('checkout_failed')
 finally:
  if got:
   try:os.unlink(lock)
   except FileNotFoundError:pass
