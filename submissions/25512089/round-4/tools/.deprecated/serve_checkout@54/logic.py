import httpx,uuid,time,re

def run(args,kit):
 d=args.get('data') if isinstance(args.get('data'),dict) else {}; text=str(args.get('text') or '')
 sku_req=str(d.get('sku') or d.get('item') or '').lower().strip(); hay=(text+' '+sku_req+' '+str(d.get('name') or '')).lower()
 gm=re.search(r'(?:등급|grade)\s*([abc])\b',hay,re.I); grade=gm.group(1).upper() if gm else None
 qm=re.search(r'(\d+)\s*(?:개|병|ea|units?)\b',hay,re.I)
 qty=int(d['qty']) if d.get('qty') is not None else (int(qm.group(1)) if qm else 1)
 if qty<1:return {'state':'rejected','reply':'수량은 1개 이상이어야 합니다.'}
 if kit.testing: units=d.get('_units') or [{'sku':'water-500ml','name':'생수 500ml','unit':'u-001','grade':'C','cert':'cert-001','price':2850,'cost':2000,'expires_at':4102444800}]
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();units=r.json()['units']
 now=int(time.time()); cs=[]
 for u in units:
  if u.get('expires_at') is not None and int(u['expires_at'])<=now: continue
  us=str(u.get('sku','')).lower(); un=str(u.get('name','')).lower()
  if sku_req and sku_req!=us and sku_req not in un: continue
  if not sku_req and not any(x in hay for x in ('생수','water',us,un)): continue
  if grade and str(u.get('grade','')).upper()!=grade: continue
  cs.append(u)
 if len(cs)<qty:return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효 재고가 없습니다.'}
 u=cs[0]; price=int(d.get('price') or u.get('price') or 0)
 if price<=int(u.get('cost') or 0):return {'state':'rejected','reply':'현재 가격으로는 판매할 수 없습니다.'}
 p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
 return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 {qty}개 주문을 확인했습니다. 개당 {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
