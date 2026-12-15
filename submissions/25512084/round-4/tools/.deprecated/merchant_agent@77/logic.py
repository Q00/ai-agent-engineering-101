import importlib.util,base64,json,time,httpx,math

def run(args,kit):
 spec=importlib.util.spec_from_file_location('merchant76','tools/.deprecated/merchant_agent@76/logic.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 r=m.run(args,kit)
 data=r.get('data')
 if not isinstance(data,dict) or not data.get('checkout_jwt'):return r
 try:
  jwt=data['checkout_jwt'];part=jwt.split('.')[1];p=json.loads(base64.urlsafe_b64decode(part+'='*((-len(part))%4)))
  unit=p['unit'];price=int(p['price']);sku=p['item']
  with httpx.Client(timeout=15) as c:
   x=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});x.raise_for_status();body=x.json()
  if isinstance(body,dict) and isinstance(body.get('body'),dict):body=body['body']
  rows=body.get('items',body.get('units',body.get('inventory',[])))
  matches=[u for u in rows if u.get('unit')==unit and str(u.get('sku','')).lower()==str(sku).lower()]
  if len(matches)!=1:raise ValueError('unit not verified')
  u=matches[0];expiry=float(u['expires_at']);expiry=expiry/1000 if expiry>1e11 else expiry
  cost=int(u['cost'])
  if cost<0 or price<=0:raise ValueError('invalid cost')
  if expiry<=time.time():raise ValueError('expired')
  if expiry-time.time()>86400 and price-(price//100)-210<cost:
   return {'reply':'요청하신 가격은 현재 판매 조건에 맞지 않아 결제서를 발급하지 않았습니다. 상품의 현재 가격을 다시 확인해 주세요.','state':'input_required'}
  return r
 except Exception:
  return {'reply':'재고와 결제 조건을 안전하게 확인하지 못해 결제서를 발급하지 않았습니다. 잠시 후 다시 요청해 주세요.','state':'input_required'}
