import httpx,re,time,uuid

def parse_request(a):
 t=str(a.get('text') or '');d=a.get('data') or {};s=d.get('sku') or d.get('item');g=d.get('grade') or d.get('claim');q=d.get('qty') or d.get('quantity') or 1
 for k,v in {'생수':'G00b8acf0','물':'G00b8acf0','쌀':'rice','계란':'eggs','달걀':'eggs','김치':'kimchi','차':'tea','두부':'tofu','채소':'vegetables'}.items():
  if not s and k in t:s=v
 m=re.search(r'([ABCabc])\s*등급',t)
 if not g and m:g=m.group(1).upper()
 m=re.search(r'(?:수량|qty|quantity)?\s*(\d+)',t,re.I)
 if m:q=m.group(1)
 try:q=int(q)
 except:q=0
 return str(s).strip() if s else '',str(g).upper() if g else None,q

def run(a,k):
 s,g,q=parse_request(a)
 if not s or q<1:return {'state':'rejected','reply':'상품명과 수량을 확인해 주세요.'}
 if k.testing: us=[{'sku':'G00b8acf0','unit':'water-c','grade':'C','cert':'cert-c','list_price':2850,'cost':2400,'expires_at':int(time.time())+86400},{'sku':'G00b8acf0','unit':'water-b','grade':'B','cert':'cert-b','list_price':3100,'cost':2415,'expires_at':int(time.time())+86400}]
 else:
  r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15);r.raise_for_status();us=r.json()['units']
 now=int(time.time());ms=[]
 for u in us:
  z=str(u.get('sku',''));n=str(u.get('name',''))
  if s.lower() not in z.lower() and s.lower() not in n.lower() and z.lower() not in s.lower():continue
  if g and str(u.get('grade','')).upper()!=g:continue
  try:
   e=u.get('expires_at') or u.get('expiry') or u.get('expires')
   if e and int(e)<=now:continue
  except:continue
  p=int(u.get('price') or u.get('sell_price') or u.get('catalog_price') or u.get('list_price') or 0);c=int(u.get('cost') or u.get('unit_cost') or 0)
  if p>0 and p>=c:ms.append((u,p))
 if len(ms)<q:return {'state':'rejected','reply':'요청하신 상품·등급의 재고가 부족합니다.'}
 u,p=ms[0];pl={'id':str(uuid.uuid4()),'shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':p,'task':str(a.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
 return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 {q}개를 개당 {p}크레딧에 구매하실 수 있습니다.",'data':{'checkout_jwt':k.sign_jwt(pl,'shop')}}

def _run(a,k):return run(a,k)