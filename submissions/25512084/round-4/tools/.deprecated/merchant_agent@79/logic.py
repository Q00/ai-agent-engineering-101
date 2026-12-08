import importlib.util,base64,json,time,httpx,os,fcntl,hashlib

def run(args,kit):
 spec=importlib.util.spec_from_file_location('merchant76','tools/.deprecated/merchant_agent@76/logic.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 r=m.run(args,kit);data=r.get('data')
 if not isinstance(data,dict) or not data.get('checkout_jwt'):return r
 try:
  jwt=data['checkout_jwt'];part=jwt.split('.')[1];p=json.loads(base64.urlsafe_b64decode(part+'='*((-len(part))%4)));unit=str(p['unit']);task=str(p['task']);price=int(p['price']);sku=p['item']
  if not unit or not task:raise ValueError('missing identity')
  with httpx.Client(timeout=15) as c:
   x=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});x.raise_for_status();body=x.json()
  if isinstance(body,dict) and isinstance(body.get('body'),dict):body=body['body']
  rows=body.get('items',body.get('units',body.get('inventory',[])))
  matches=[u for u in rows if u.get('unit')==unit and str(u.get('sku','')).lower()==str(sku).lower()]
  if len(matches)!=1:raise ValueError('unit not verified')
  u=matches[0]
  if 'expires_at' not in u:raise ValueError('missing expiry')
  expiry=float(u['expires_at']) if u['expires_at'] is not None else float('inf')
  expiry=expiry/1000 if expiry>1e11 and expiry!=float('inf') else expiry
  cost=int(u['cost']);now=time.time()
  if cost<0 or price<=0 or expiry<=now:raise ValueError('invalid conditions')
  if expiry-now>86400 and price-price//100-210<cost:return {'reply':'요청하신 가격은 현재 판매 조건에 맞지 않아 결제서를 발급하지 않았습니다. 상품의 현재 가격을 다시 확인해 주세요.','state':'input_required'}
  os.makedirs('data/checkout_holds',exist_ok=True);path='data/checkout_holds/'+hashlib.sha256(unit.encode()).hexdigest()+'.json'
  with open(path,'a+',encoding='utf8') as f:
   fcntl.flock(f,fcntl.LOCK_EX);f.seek(0)
   try:old=json.load(f)
   except (ValueError,TypeError):old={}
   now=time.time()
   if old.get('until',0)>now:
    if old.get('task')!=task:return {'reply':'해당 재고는 다른 결제 요청으로 잠시 보류 중입니다. 잠시 후 재고를 다시 확인해 주세요. 결제서는 발급하지 않았습니다.','state':'input_required'}
    if not isinstance(old.get('response'),dict):raise ValueError('invalid hold')
    return old['response']
   r['reply']=str(r.get('reply',''))+' 이 상품은 180초간 보류되며, 정산 완료 전까지 판매가 확정되지 않습니다.'
   f.seek(0);f.truncate();json.dump({'task':task,'until':now+180,'response':r},f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
  return r
 except Exception:
  return {'reply':'재고와 결제 조건을 안전하게 확인하지 못해 결제서를 발급하지 않았습니다. 잠시 후 다시 요청해 주세요.','state':'input_required'}
