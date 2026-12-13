import httpx,uuid,time,re

def norm(x): return str(x or '').strip().lower()
def parse(a):
 t=str(a.get('text') or ''); d=a.get('data') or {}; s=d.get('sku') or d.get('item'); g=d.get('grade') or d.get('claim'); q=d.get('qty') or d.get('quantity') or 1
 try:q=int(q)
 except:q=1
 if not s:
  for x in re.findall(r'[A-Za-z0-9][A-Za-z0-9_-]*',t):
   if '-' in x:s=x;break
  if not s and ('생수' in t or '물' in t):s='water'
  elif not s and '쌀' in t:s='rice'
 if not g:
  m=re.search(r'([ABC])\s*(?:등급|grade)',t,re.I); g=m.group(1) if m else None
 m=re.search(r'(\d+)\s*(?:개|병|팩|units?)',t,re.I)
 if m:q=int(m.group(1))
 return norm(s),str(g).upper() if g else None,max(1,q)
def run(a,kit):
 s,g,q=parse(a)
 if not s:return {'state':'rejected','reply':'상품명 또는 SKU를 확인해 주세요.'}
 now=int(time.time())
 if kit.testing:u=[{'sku':'WATER-C','unit':'unit-1','grade':'C','cert':'cert-1','price':2850,'cost':2500,'expires_at':now+86400}]
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();u=r.json()['units']
 f=[]
 for x in u:
  z=norm(x.get('sku'));n=norm(x.get('name'))
  if not(s==z or s in z or s in n or ('생수' in s and ('water' in z or '생수' in n))):continue
  if g and str(x.get('grade','')).upper()!=g:continue
  e=x.get('expires_at') or x.get('expiry') or x.get('expires')
  if e and int(e)<=now:continue
  p=int(x.get('price') or x.get('sell_price') or 0);c=int(x.get('cost') or x.get('unit_cost') or 0)
  if p>c and x.get('unit') and x.get('cert'):f.append((x,p))
 if len(f)<q:return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효한 재고가 없습니다.'}
 x,p=f[0];payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':p,'task':str(a.get('task_id') or uuid.uuid4()),'currency':'credits','iat':now,'unit':x['unit'],'claim':x['grade'],'cert':x['cert']}
 return {'state':'completed','reply':f"{x['sku']} {x['grade']}등급 {p}크레딧 주문용 결제 토큰을 발급했습니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
