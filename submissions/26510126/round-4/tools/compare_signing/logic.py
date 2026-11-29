import json,time,httpx,importlib.util,base64,math,re
from pathlib import Path
def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();inv=r.json();locks=json.load(open('checkout_locks.json'));held=json.load(open('archive/gen1-20261128/cutover.json')).get('held',[]);labels=json.load(open('test_o18_labels.json'));prices=json.load(open('prices.json'));Path('test_prices.json').write_text(json.dumps(prices))
 def load(n,p):
  s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
 live=load('live','tools/customer_handler/logic.py');candidate=load('candidate','test_handler_choice_logic.py');orig=httpx.get
 class Resp:
  def raise_for_status(self):pass
  def json(self):return inv
 class K:
  market=kit.market;name=kit.name;shop_url=kit.shop_url;testing=True
  def token(self,role):return 'stub'
  def sign_jwt(self,payload,role):return 'stub.'+base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')+'.stub'
 httpx.get=lambda *a,**k:Resp();rows=[];counts=[[0,0],[0,0]]
 try:
  for line in open('logs/talk.jsonl'):
   try:z=json.loads(line)
   except ValueError:continue
   if float(z.get('ts',0))<1795867200:continue
   i=len(rows);outs=[]
   for j,fn in enumerate((live.run,candidate.run)):
    Path('test_checkout_locks.json').write_text(json.dumps(locks));start=time.monotonic()
    try:
     result=fn({'text':z.get('text',''),'task_id':'test'},K());t=(result.get('data') or {}).get('checkout_jwt');p=json.loads(base64.urlsafe_b64decode(t.split('.')[1]+'='*(-len(t.split('.')[1])%4))) if t else None;ok=False
     if p:
      u=next(u for u in inv['units'] if u['unit']==p['unit']);exp=u.get('expires_at');label=labels.get(str(i),'');text=z.get('text','');named=(p['item'] in label or p['item'] in re.findall(r'G[0-9a-fA-F]{8}',text) or (i in (11,48) and '사과' in label and '사과' in u['name']) or (i==57 and '찰보리빵' in label and '찰보리빵' in u['name']) or (i==62 and '배추김치' in text and '배추김치' in u['name']));validexp=(isinstance(exp,(int,float)) and exp>time.time()) or (u.get('kind')=='goods' and exp is None);discount=isinstance(exp,(int,float)) and 0<exp-time.time()<5400 and p['price']>math.ceil(210/.99) and prices.get('_urgent_units',{}).get(u['unit'])==p['price']
      ok=named and p['item']==u['sku'] and p['unit'] not in locks and p['unit'] not in held and (p['price']>=math.ceil((u['cost']+210)/.99) or discount) and validexp and time.monotonic()-start<20
      if ('C·기한짧음 제외' in label or 'C 제외' in label) and (u['grade']=='C' or not isinstance(exp,(int,float)) or exp-time.time()<43200):ok=False
      counts[j][0 if ok else 1]+=1
     outs.append({'payload':p,'ok':ok if p else None,'reply':result.get('reply')})
    except Exception as e:outs.append({'error':str(e)})
   rows.append({'index':i,'text':z.get('text'),'label':labels.get(str(i)),'live':outs[0],'candidate':outs[1]})
 finally:httpx.get=orig
 Path('test_compare_signing.json').write_text(json.dumps(rows,ensure_ascii=False));return {'lines':len(rows),'live':{'right':counts[0][0],'wrong':counts[0][1]},'candidate':{'right':counts[1][0],'wrong':counts[1][1]},'errors':[r for r in rows if r['live'].get('error') or r['candidate'].get('error')],'shoe':[r for r in rows if 'Gca5eec8c' in r['text']]}
