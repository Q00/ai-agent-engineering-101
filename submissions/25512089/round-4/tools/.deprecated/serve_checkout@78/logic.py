import re,time,uuid,httpx

def _parse(a):
 t=str(a.get('text') or '');d=a.get('data') or {};s=d.get('sku') or d.get('item');g=d.get('grade') or d.get('claim');q=d.get('qty',d.get('quantity',1))
 if not s:
  m=re.search(r'([A-Za-z][A-Za-z0-9_.-]*|생수|물)',t,re.I);s=m.group(1) if m else ''
 if not g:
  m=re.search(r'([A-Za-z])\s*등급',t,re.I);g=m.group(1).upper() if m else None
 m=re.search(r'(\d+)\s*(?:개|병|팩|봉|ea)',t,re.I)
 if m:q=int(m.group(1))
 try:q=max(1,int(q))
 except:q=1
 return str(s),g,q

def _expired(u):
 v=u.get('expires_at',u.get('expiry',u.get('expiration')))
 if not v:return False
 try:return float(v)<=time.time()
 except:return False

def run(a,kit):
 s,g,q=_parse(a)
 if kit.testing: us=[{'sku':'water','name':'생수','unit':'unit-water-1','grade':'C','cert':'cert-water','quantity':3}]
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();us=r.json()['units']
 ms=[]
 for u in us:
  x=str(u.get('sku',''));n=str(u.get('name',''));ok=s.lower() in x.lower() or s.lower() in n.lower() or (s in ('생수','물') and ('water' in x.lower() or '생수' in n))
  if ok and (not g or str(u.get('grade','')).upper()==g) and not _expired(u) and int(u.get('quantity',u.get('qty',1)))>=q:ms.append(u)
 if not ms:return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효한 재고가 없습니다.'}
 u=ms[0];price={'C':2850,'B':3100,'A':3400}.get(str(u.get('grade','')).upper(),int(u.get('list_price',0) or 0))
 if not price or not u.get('unit') or not u.get('cert'):return {'state':'rejected','reply':'현재 판매 정보가 없습니다.'}
 p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(a.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
 return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 {price}크레딧으로 주문 가능합니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
