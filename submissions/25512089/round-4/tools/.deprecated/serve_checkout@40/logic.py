import httpx,time,uuid,re

def _units(k):
 if k.testing:return [{'sku':'water','name':'생수','unit':'unit-water-c-1','grade':'C','cert':'cert-water-c-1','price':2850,'expires_at':'2099-12-31T23:59:59Z'},{'sku':'water','name':'생수','unit':'unit-water-b-1','grade':'B','cert':'cert-water-b-1','price':3100,'expires_at':'2099-12-31T23:59:59Z'},{'sku':'rice','name':'쌀','unit':'unit-rice-a-1','grade':'A','cert':'cert-rice-a-1','price':5000,'expires_at':'2099-12-31T23:59:59Z'}]
 r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop')},timeout=15);r.raise_for_status();return r.json()['units']
def _exp(u):
 x=u.get('expires_at') or u.get('expiry') or u.get('expires')
 if not x:return False
 try:
  from datetime import datetime,timezone
  d=datetime.fromisoformat(str(x).replace('Z','+00:00'));d=d if d.tzinfo else d.replace(tzinfo=timezone.utc);return d.timestamp()<=time.time()
 except:return False
def run(a,k):
 text=str(a.get('text') or '');d=a.get('data') or {}; sku=str(d.get('sku') or '').strip().lower(); grade=str(d.get('grade') or '').upper().strip()
 try:q=int(d.get('qty') or d.get('quantity') or 1)
 except:q=1
 low=text.lower(); recognized=bool(sku)
 if not sku:
  for key,vals in [('water',('생수','물','water')),('rice',('쌀','rice')),('egg',('계란','달걀','egg')),('kimchi',('김치','kimchi')),('tea',('차','tea')),('tofu',('두부','tofu'))]:
   if any(v in text or v in low for v in vals):sku=key;recognized=True;break
  if re.search(r'\b[a-z][a-z0-9_-]{1,30}\b',low):recognized=False
 if not recognized:return {'state':'rejected','reply':'지원하지 않는 상품입니다.'}
 m=re.search(r'([ABC])\s*등급',text,re.I)
 if m:grade=m.group(1).upper()
 m=re.search(r'(\d+)\s*(?:개|병|봉|팩|단위)',text)
 if m:q=int(m.group(1))
 if q<1 or q>20:return {'state':'rejected','reply':'구매 수량을 확인해 주세요.'}
 us=[u for u in _units(k) if not _exp(u) and str(u.get('sku','')).lower()==sku and (not grade or str(u.get('grade','')).upper()==grade)]
 if len(us)<q:return {'state':'rejected','reply':'요청하신 상품·등급·수량의 재고가 부족합니다.'}
 u=us[0];price=int(u.get('price') or u.get('sale_price') or 0)
 if price<=0:return {'state':'rejected','reply':'상품 가격을 확인할 수 없습니다.'}
 p={'id':str(uuid.uuid4()),'shop':k.name,'shop_url':k.shop_url,'item':u['sku'],'price':price,'task':str(a.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
 return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 1개, {price}크레딧입니다.",'data':{'checkout_jwt':k.sign_jwt(p,'shop')}}
