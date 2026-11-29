import json,httpx,time,importlib.util,base64
from pathlib import Path

def test(run,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();inv=r.json();Path('test_handler_inventory.json').write_text(json.dumps(inv,ensure_ascii=False))
 original=httpx.get
 class Resp:
  def raise_for_status(self):pass
  def json(self):return inv
 class StubKit:
  market=kit.market;name=kit.name;shop_url=kit.shop_url;testing=True
  def token(self,role):return 'stub'
  def sign_jwt(self,payload,role):return 'stub.'+base64.urlsafe_b64encode(json.dumps(payload,ensure_ascii=False).encode()).decode().rstrip('=')+'.stub'
 stub=StubKit();httpx.get=lambda *a,**k:Resp()
 spec=importlib.util.spec_from_file_location('live','tools/customer_handler/logic.py');live=importlib.util.module_from_spec(spec);spec.loader.exec_module(live)
 # Independent labels transcribed from the customer lines; unlabeled checkouts are wrong.
 labels={11:'G36ca7485',21:'G05c7db55',22:'G05c7db55',37:'G040fe989',39:'G040fe989',48:'G36ca7485',50:'G0d8316fb',57:'G040fe989',74:'G040fe989'}
 counts=[[0,0],[0,0]];rows=[]
 try:
  with open('logs/talk.jsonl',encoding='utf-8') as f:
   for line in f:
    try:row=json.loads(line)
    except ValueError:continue
    if float(row.get('ts',0))>=1795867200:rows.append(row)
  for i,row in enumerate(rows):
   for j,fn in enumerate((live.run,run)):
    Path('test_checkout_locks.json').write_text('{}');start=time.monotonic();result=fn({'text':str(row.get('text','')),'task_id':'test'},stub);elapsed=time.monotonic()-start
    token=(result.get('data') or {}).get('checkout_jwt')
    if token:
     try:
      part=token.split('.')[1];p=json.loads(base64.urlsafe_b64decode(part+'='*(-len(part)%4)));u=next(x for x in inv['units'] if x.get('unit')==p['unit']);floor=__import__('math').ceil((u['cost']+210)/.99);ok=i in labels and p['item']==labels[i] and p['item']==u['sku'] and p['price']>=floor and u['expires_at']>time.time() and elapsed<20
     except Exception:ok=False
     counts[j][0 if ok else 1]+=1
  print('live right=%d wrong=%d; new right=%d wrong=%d; lines=%d'%(*counts[0],*counts[1],len(rows)))
  assert counts[1][1]==0 and counts[1][0]>=1
  if sum(counts[0]):assert counts[1][0]>=counts[0][0]
 finally:httpx.get=original
