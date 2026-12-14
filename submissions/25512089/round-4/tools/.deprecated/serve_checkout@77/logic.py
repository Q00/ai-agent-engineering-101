import re,time,uuid,httpx

def _parse(a):
 t=str(a.get('text') or ''); d=a.get('data') or {}; sku=d.get('sku') or d.get('item'); g=d.get('grade') or d.get('claim'); q=d.get('qty',d.get('quantity',1))
 if not sku:
  m=re.search(r'([A-Za-z][A-Za-z0-9_.-]*|생수|물|쌀|계란|김치|차|채소|두부)',t,re.I); sku=m.group(1) if m else ''
 if not g:
  m=re.search(r'([A-Za-z])\s*등급',t,re.I); g=m.group(1).upper() if m else None
 m=re.search(r'(\d+)\s*(?:개|병|팩|봉|ea)',t,re.I)
 if m:q=int(m.group(1))
 try:q=max(1,int(q))
 except:q=1
 return str(sku),g,q

def _expired(u):
 v=u.get('expires_at',u.get('expiry',u.get('expiration')))
 if not v:return False
 try:return float(v)<=time.time()
 except:return str(v).replace('Z','')<time.strftime('%Y-%m-%dT%H:%M:%S')

def run(args,kit):
 sku,g,q=_parse(args)
 if kit.testing: units=[{'sku':'water','name':'생수','unit':'unit-water-1','grade':'C','cert':'cert-water','price':2850,'quantity':3}]
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();units=r.json()['units']
 ms=[]
 for u in units:
  us=str(u.get('sku',''));nm=str(u.get('name',''))
  nameok=sku.lower() in us.lower() or sku.lower() in nm.lower() or (sku in ('생수','물') and ('water' in us.lower() or '생수' in nm))
  if not nameok or (g and str(u.get('grade','')).upper()!=g) or _expired(u):continue
  if int(u.get('quantity',u.get('qty',1)))>=q:ms.append(u)
 if not ms:return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효한 재고가 없습니다.'}
 u=ms[0];price=int(u.get('price',u.get('sell_price',u.get('unit_price',0))))
 if price<=0 or not u.get('unit') or not u.get('cert'):return {'state':'rejected','reply':'현재 판매 가능한 가격 또는 인증 정보가 없습니다.'}
 p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
 return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 {price}크레딧으로 주문을 진행할 수 있습니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
