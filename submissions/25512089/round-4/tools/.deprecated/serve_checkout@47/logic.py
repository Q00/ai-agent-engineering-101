import httpx,uuid,time,re
from datetime import datetime

def run(args,kit):
 text=str(args.get('text') or '')
 data=args.get('data') or {}
 if kit.testing:
  units=[{'sku':'WATER-C-001','unit':'unit-c-001','grade':'C','cert':'cert-c-001','product':'생수','price':2850,'expires_at':'2099-12-31T23:59:59Z','available':True},{'sku':'WATER-B-001','unit':'unit-b-001','grade':'B','cert':'cert-b-001','product':'생수','price':3100,'expires_at':'2099-12-31T23:59:59Z','available':True}]
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();units=r.json()['units']
 raw=(text+' '+str(data.get('sku',''))+' '+str(data.get('product',''))).lower(); sku=str(data.get('sku') or '')
 grade=data.get('grade'); m=re.search(r'([abc])\s*등급',raw,re.I)
 if not grade and m: grade=m.group(1).upper()
 qty=int(data.get('qty') or data.get('quantity') or 1)
 found=[]
 for u in units:
  if not u.get('available',True) or (sku and u.get('sku')!=sku): continue
  if not sku and not ('생수' in raw or 'water' in raw or str(u.get('product','')).lower() in raw): continue
  if grade and str(u.get('grade','')).upper()!=str(grade).upper(): continue
  exp=u.get('expires_at') or u.get('expiry')
  if exp and datetime.fromisoformat(str(exp).replace('Z','+00:00')).timestamp()<=time.time(): continue
  found.append(u)
 if qty<1 or len(found)<qty:return {'state':'rejected','reply':'요청하신 상품·등급의 재고가 부족합니다.'}
 u=found[0]; price=int(u.get('price') or (2850 if u['grade']=='C' else 3100))
 p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
 return {'state':'completed','reply':f"{u.get('product','생수')} {u['grade']}등급 {qty}개 주문을 확인했습니다. 총 {price*qty}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
