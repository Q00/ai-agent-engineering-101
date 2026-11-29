import json,httpx,time,importlib.util,base64,math
from pathlib import Path

def test(run,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
 r.raise_for_status()
 inv=r.json()
 locks=json.loads(Path('checkout_locks.json').read_text(encoding='utf-8'))
 held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text(encoding='utf-8')).get('held',[])
 prices=Path('prices.json').read_text(encoding='utf-8')
 discounts=json.loads(prices).get('_urgent_units',{})
 spec=importlib.util.spec_from_file_location('live','tools/customer_handler/logic.py')
 live=importlib.util.module_from_spec(spec)
 spec.loader.exec_module(live)
 labels={11:['G36ca7485'],21:['G05c7db55'],22:['G05c7db55'],37:['G040fe989'],39:['G040fe989'],48:['G36ca7485'],50:['G0d8316fb'],57:['G040fe989'],62:['Gee21123c'],74:['G040fe989'],85:['Gd0f87f7d','G440646f0'],86:['Gca5eec8c']}
 counts=[[0,0],[0,0]]
 rows=[]
 class Response:
  def raise_for_status(self):pass
  def json(self):return json.loads(Path('test_handler_inventory.json').read_text(encoding='utf-8'))
 class Stub:
  market=kit.market
  name=kit.name
  shop_url=kit.shop_url
  testing=True
  def token(self,role):return 'stub'
  def sign_jwt(self,payload,role):
   encoded=base64.urlsafe_b64encode(json.dumps(payload,ensure_ascii=False).encode()).decode().rstrip('=')
   return 'stub.'+encoded+'.stub'
 with open('logs/talk.jsonl',encoding='utf-8') as customer_log:
  for line in customer_log:
   try:row=json.loads(line)
   except ValueError:continue
   if float(row.get('ts',0))>=1795867200:rows.append(row)
 orig=httpx.get
 httpx.get=lambda *args,**kwargs:Response()
 try:
  for i,row in enumerate(rows):
   for j,fn in enumerate((live.run,run)):
    Path('test_handler_inventory.json').write_text(json.dumps(inv,ensure_ascii=False),encoding='utf-8')
    Path('test_checkout_locks.json').write_text(json.dumps(locks),encoding='utf-8')
    Path('test_prices.json').write_text(prices,encoding='utf-8')
    start=time.monotonic()
    result=fn({'text':str(row.get('text','')),'task_id':'test'},Stub())
    elapsed=time.monotonic()-start
    token=(result.get('data') or {}).get('checkout_jwt')
    if not token:continue
    try:
     part=token.split('.')[1]
     p=json.loads(base64.urlsafe_b64decode(part+'='*(-len(part)%4)))
     u=next(unit for unit in inv['units'] if unit.get('unit')==p['unit'])
     floor=math.ceil((u['cost']+210)/.99)
     expiry=u.get('expires_at')
     remaining=expiry-time.time() if isinstance(expiry,(int,float)) else None
     markdown=type(p['price']) is int and p['price']*99>21000 and remaining is not None and 0<remaining<5400 and isinstance(discounts,dict) and discounts.get(u['unit'])==p['price']
     valid_expiry=(u.get('kind')=='goods' and expiry is None) or (remaining is not None and remaining>0)
     ok=p['item'] in labels.get(i,[]) and p['item']==u['sku'] and p['unit'] not in locks and p['unit'] not in held and (p['price']>=floor or markdown) and valid_expiry and elapsed<20
     if i in (37,39,74):ok=ok and u['grade']!='C' and remaining is not None and remaining>=43200
     if i==50:ok=False
    except Exception:ok=False
    counts[j][0 if ok else 1]+=1
  print('customer lines',len(rows),'live right/wrong',counts[0],'candidate right/wrong',counts[1])
  assert counts[1][1]==0 and counts[1][0]>=1 and counts[1][0]>=counts[0][0]
 finally:httpx.get=orig
