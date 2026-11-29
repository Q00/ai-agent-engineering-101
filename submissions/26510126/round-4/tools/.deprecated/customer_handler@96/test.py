import json,httpx,time,importlib.util,base64,math
from pathlib import Path

def test(run,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();inv=r.json();Path('test_handler_inventory.json').write_text(json.dumps(inv,ensure_ascii=False));locks=json.load(open('checkout_locks.json'));held=json.load(open('archive/gen1-20261128/cutover.json')).get('held',[])
 Path('test_prices.json').write_text(Path('prices.json').read_text(encoding='utf-8'),encoding='utf-8')
 orig=httpx.get
 class Resp:
  def raise_for_status(self):pass
  def json(self):return inv
 class Stub:
  market=kit.market;name=kit.name;shop_url=kit.shop_url;testing=True
  def token(self,role):return 'stub'
  def sign_jwt(self,payload,role):return 'stub.'+base64.urlsafe_b64encode(json.dumps(payload,ensure_ascii=False).encode()).decode().rstrip('=')+'.stub'
 httpx.get=lambda *a,**k:Resp();spec=importlib.util.spec_from_file_location('live','tools/customer_handler/logic.py');live=importlib.util.module_from_spec(spec);spec.loader.exec_module(live)
 labels={11:['G36ca7485'],21:['G05c7db55'],22:['G05c7db55'],37:['G040fe989'],39:['G040fe989'],48:['G36ca7485'],50:['G0d8316fb'],57:['G040fe989'],62:['Gee21123c'],74:['G040fe989'],86:['Gca5eec8c'],85:['Gd0f87f7d','G440646f0']};counts=[[0,0],[0,0]];rows=[];signed=[]
 try:
  for line in open('logs/talk.jsonl',encoding='utf-8'):
   try:row=json.loads(line)
   except ValueError:continue
   if float(row.get('ts',0))>=1795867200:rows.append(row)
  for i,row in enumerate(rows):
   for j,fn in enumerate((live.run,run)):
    Path('test_checkout_locks.json').write_text(json.dumps(locks));start=time.monotonic();result=fn({'text':str(row.get('text','')),'task_id':'test'},Stub());elapsed=time.monotonic()-start;token=(result.get('data') or {}).get('checkout_jwt')
    if token:
     try:
      part=token.split('.')[1];p=json.loads(base64.urlsafe_b64decode(part+'='*(-len(part)%4)));u=next(x for x in inv['units'] if x.get('unit')==p['unit']);ok=i in labels and p['item'] in labels[i] and p['item']==u['sku'] and p['unit'] not in locks and p['unit'] not in held and (p['price']>=math.ceil((u['cost']+210)/.99) or (0<u.get('expires_at',0)-time.time()<5400 and p['price']>math.ceil(210/.99) and json.load(open('prices.json')).get('_urgent_units',{}).get(u['unit'])==p['price'])) and ((u.get('kind')=='goods' and u.get('expires_at') is None) or (isinstance(u.get('expires_at'),(int,float)) and u['expires_at']>time.time())) and elapsed<20
      if i in (37,39,74):ok=ok and u['grade']!='C' and u['expires_at']-time.time()>=43200
      if i==50:ok=False
      if j==1 and ok:signed.append((i,row.get('text')))
     except Exception:ok=False
     counts[j][0 if ok else 1]+=1
  print('live right/wrong',counts[0],'new right/wrong',counts[1],'signed lines',signed);assert counts[1][1]==0 and counts[1][0]>=1 and counts[1][0]>=counts[0][0]
 finally:httpx.get=orig
