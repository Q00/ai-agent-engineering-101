import httpx,time,uuid,re,datetime

def run(args,kit):
 text=str(args.get('text') or ''); data=args.get('data') or {}; wanted=str(data.get('sku') or data.get('item') or '').lower(); grade=data.get('grade') or data.get('claim'); qty=int(data.get('qty') or data.get('quantity') or 1)
 if not wanted:
  for k,vals in [('water',['생수','물','water']),('rice',['쌀','rice']),('egg',['계란','달걀','egg']),('kimchi',['김치','kimchi'])]:
   if any(v in text.lower() for v in vals): wanted=k; break
 if not grade:
  m=re.search(r'([ABC])\s*등급',text,re.I); grade=m.group(1).upper() if m else None
 m=re.search(r'(?:수량|qty|x|×)\s*(\d+)',text,re.I)
 if m: qty=int(m.group(1))
 if not wanted or qty<1:return {'state':'rejected','reply':'상품명과 올바른 수량을 알려주세요.'}
 if kit.testing: units=[{'sku':'water_c','unit':'u1','grade':'C','cert':'c1','price':2850,'name':'생수','expires_at':'2099-01-01T00:00:00+00:00'},{'sku':'rice_b','unit':'u2','grade':'B','cert':'c2','price':3100,'name':'쌀','expires_at':'2099-01-01T00:00:00+00:00'}]
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
 def valid(u):
  if grade and str(u.get('grade','')).upper()!=str(grade).upper(): return False
  exp=u.get('expires_at',u.get('expiry'))
  if exp:
   try:
    if datetime.datetime.fromisoformat(str(exp).replace('Z','+00:00')).timestamp()<time.time(): return False
   except: pass
  s=str(u.get('sku','')).lower(); n=str(u.get('name',u.get('product',''))).lower()
  return wanted==s or wanted in s or wanted in n or s in wanted
 found=[u for u in units if valid(u)]
 if len(found)<qty:return {'state':'rejected','reply':'요청하신 상품의 유효 재고가 부족합니다.'}
 u=found[0]; price=int(u.get('price',u.get('sell_price',0)))
 if price<=0:return {'state':'rejected','reply':'판매 가격을 확인할 수 없습니다.'}
 p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
 return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급, 개당 {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
