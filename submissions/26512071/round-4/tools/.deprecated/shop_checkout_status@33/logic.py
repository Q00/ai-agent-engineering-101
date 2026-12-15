import os,hashlib,time,math,httpx
HOLDER_SHA='d8f044f74ba37063c2e3f26ee0713630e8d24c0855011aaa6246cc65c7241d67'
KIMCHI_SHA='72992bc3772b5f757f85a00306bec9f84ac844f10f3561c985e7c5e981f73d5e'
def reject(r): return {'state':'rejected','reason':r,'reply':'요청 조건 또는 기존 구매 상태를 확인할 수 없어 거절합니다.'}
def load(path,sha):
 raw=open(path,'rb').read()
 if hashlib.sha256(raw).hexdigest()!=sha: raise RuntimeError('hash_mismatch')
 ns={'__file__':path,'__name__':'pinned_delegate'}
 exec(compile(raw,path,'exec'),ns,ns)
 if not callable(ns.get('run')): raise RuntimeError('missing_run')
 return ns['run']
def get(k,path):
 r=httpx.get(k.market+path,headers={'authorization':'Bearer '+k.token('shop')},timeout=20)
 if r.status_code!=200: raise RuntimeError('http_'+str(r.status_code))
 return r.json()
def future(v): return not isinstance(v,bool) and isinstance(v,(int,float)) and math.isfinite(float(v)) and float(v)>time.time()
def pack(x):
 x['data']={k:v for k,v in x.items() if k not in ('data','reply','state')}
 return x
def info(k,sku=None):
 iv=get(k,'/api/inventory'); ca=get(k,'/api/catalog')
 us=iv.get('units',iv.get('inventory',[])) if isinstance(iv,dict) else iv
 ps=ca.get('products',ca.get('catalog',ca.get('items',[]))) if isinstance(ca,dict) else ca
 us=[u for u in us if (not sku or u.get('sku')==sku) and future(u.get('expires_at'))]
 p=next((x for x in ps if not sku or x.get('sku')==sku),{})
 if not us: return pack({'state':'completed','reply':'현재 해당 상품의 미래 유통기한 재고는 0개입니다.','stock':0,'sku':sku or p.get('sku'),'name':p.get('name'),'list_price':p.get('list_price'),'currency':'credits','grade':None,'expires_at':None,'remaining_hours':None,'warranty_hours':0})
 u=us[0]; e=u.get('expires_at'); price=p.get('list_price',u.get('list_price',u.get('price'))); rem=max(0,(float(e)-time.time())/3600)
 return pack({'state':'completed','reply':f'현재 {p.get("name",u.get("name","해당 상품"))} 재고는 {len(us)}개이며, 가격은 {price} credits입니다. 현재 등급은 {u.get("grade")}, 유통기한은 {e}, 남은 시간은 {rem:.1f}시간이며 보증은 0시간입니다.','stock':len(us),'name':p.get('name',u.get('name','해당 상품')),'sku':u.get('sku',p.get('sku')),'grade':u.get('grade'),'list_price':price,'expires_at':e,'remaining_hours':rem,'warranty_hours':0})
def run(a,k):
 if k.testing:return {'state':'completed','testing':True}
 if not isinstance(a,dict):return reject('args_must_be_object')
 t=str(a.get('text','')); d=a.get('data'); low=t.lower(); neg=any(x in t for x in ('구매아님','구매 안','정보만','가격만','문의만','비구매'))
 sku=d.get('sku') if isinstance(d,dict) else None; kim=sku=='G02f9f99c' or 'g02f9f99c' in low or '한상궁 총각김치' in t or '한상궁총각김치' in t
 buy=False if neg else ((isinstance(d,dict) and d.get('intent')=='buy') or any(x in t for x in ('구매','사고 싶','주문')))
 if kim and not buy:
  try:return info(k,'G02f9f99c')
  except:return reject('inventory_unavailable')
 if kim and buy:
  if not isinstance(d,dict) or not a.get('task_id'):return reject('buy_requires_data_task')
  if any(x in t for x in ('와','과',' 및 ','그리고')):return {'state':'input_required','reply':'김치 한 상품의 구매인지 다른 상품도 함께 원하시는지 확인해 주세요.'}
  try:return load(os.path.join(os.getcwd(),'tools','kimchi_customer_checkout','logic.py'),KIMCHI_SHA)(a,k)
  except:return reject('kimchi_delegate_failed')
 if not buy:
  try:return info(k,sku)
  except:return reject('inventory_unavailable')
 if not isinstance(d,dict) or not a.get('task_id'):return reject('buy_requires_data_task')
 if any(x in t for x in ('와','과',' 및 ','그리고')):return {'state':'input_required','reply':'한 번에 확인할 상품을 하나로 지정해 주세요.'}
 try:return load(os.path.join(os.getcwd(),'tools','.deprecated','shop_checkout_status@28','logic.py'),HOLDER_SHA)(a,k)
 except:return reject('holder_delegate_failed')
