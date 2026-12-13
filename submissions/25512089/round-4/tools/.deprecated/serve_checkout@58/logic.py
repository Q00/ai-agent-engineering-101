import httpx,time,uuid,re

def run(args,kit):
 text=str(args.get('text') or ''); data=args.get('data') or {}; data=data if isinstance(data,dict) else {}
 if kit.testing: units=[{'sku':'G00b8acf0','unit':'u-c','grade':'C','cert':{'x':1},'expires_at':int(time.time())+86400},{'sku':'G00b8acf0','unit':'u-b','grade':'B','cert':{'x':2},'expires_at':int(time.time())+86400}]
 else:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json()['units']
 sku=str(data.get('sku') or '').lower(); grade=str(data.get('grade') or '').upper(); qty=int(data.get('qty') or data.get('quantity') or 1)
 if not sku and any(x in text for x in ['생수','물','water']): sku='g00b8acf0'
 if not sku:
  m=re.search(r'G[0-9A-Fa-f]+',text); sku=m.group(0).lower() if m else ''
 m=re.search(r'([ABC])\s*등급',text.upper()); grade=m.group(1) if m else grade
 m=re.search(r'(\d+)\s*(?:개|병)',text); qty=int(m.group(1)) if m else qty
 if qty<1 or qty>100:return {'state':'rejected','reply':'주문 수량을 확인해 주세요.'}
 now=int(time.time()); ms=[u for u in units if str(u.get('sku','')).lower()==sku and (not grade or str(u.get('grade','')).upper()==grade) and float(u.get('expires_at',0))>now]
 if len(ms)<qty:return {'state':'rejected','reply':'요청하신 재고가 부족합니다.'}
 u=ms[0]; price={'C':2850,'B':3100,'A':3300}.get(str(u.get('grade','')).upper(),0); cost=int(u.get('cost') or 0)
 if price<=cost:return {'state':'rejected','reply':'현재 수익성이 확인되지 않습니다.'}
 p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
 return {'state':'completed','reply':f"{u['sku']} {u['grade']}등급 {qty}개, 개당 {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
