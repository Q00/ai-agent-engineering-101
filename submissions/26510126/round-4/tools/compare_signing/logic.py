import json,time,httpx,importlib.util,base64,math
from pathlib import Path

def run(args,kit):
 inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8).json();Path('test_o18_inventory.json').write_text(json.dumps(inv,ensure_ascii=False));locks=json.load(open('checkout_locks.json'));labels=json.load(open('test_o18_labels.json'))
 def load(name,path):
  s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
 live=load('live','tools/customer_handler/logic.py');candidate=load('candidate','tools/o18_candidate/logic.py');original=httpx.get
 class Response:
  def raise_for_status(self):pass
  def json(self):return inv
 class K:
  market=kit.market;name=kit.name;shop_url=kit.shop_url;testing=True
  def token(self,role):return 'stub'
  def sign_jwt(self,payload,role):return 'stub.'+base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')+'.stub'
 httpx.get=lambda *a,**k:Response();rows=[];counts=[[0,0],[0,0]]
 try:
  for line in open('logs/talk.jsonl',encoding='utf-8'):
   try:z=json.loads(line)
   except:continue
   if float(z.get('ts',0))<1795867200:continue
   i=len(rows);out=[]
   for j,fn in enumerate((live.run,candidate.run)):
    Path('test_checkout_locks.json').write_text(json.dumps(locks));Path('test_o18_candidate_locks.json').write_text(json.dumps(locks));start=time.monotonic()
    try:
     r=fn({'text':z.get('text',''),'task_id':'test'},K());p=r.get('checkout');t=(r.get('data') or {}).get('checkout_jwt')
     if t:p=json.loads(base64.urlsafe_b64decode(t.split('.')[1]+'='*(-len(t.split('.')[1])%4)))
     elapsed=time.monotonic()-start;ok=False
     if p:
      u=next(u for u in inv['units'] if u['unit']==p['unit']);label=labels.get(str(i),'');ok=(p['item']==u['sku'] and p['unit'] not in locks and p['price']>=math.ceil((u['cost']+210)/.99) and u['expires_at']>time.time() and elapsed<20 and ((p['item'] in label) or (i in (11,48) and '사과' in label and '사과' in u['name']) or (i==57 and '찰보리빵' in label and '찰보리빵' in u['name'])))
      if ('C·기한짧음 제외' in label or 'C 제외' in label) and (u['grade']=='C' or u['expires_at']-time.time()<43200):ok=False
      counts[j][0 if ok else 1]+=1
     out.append({'payload':p,'ok':ok if p else None,'elapsed':elapsed})
    except Exception as e:out.append({'error':str(e)})
   rows.append({'index':i,'text':z.get('text'),'label':labels.get(str(i)),'live':out[0],'candidate':out[1]})
 finally:httpx.get=original
 Path('test_compare_signing.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2));return {'lines':len(rows),'live':{'right':counts[0][0],'wrong':counts[0][1]},'candidate':{'right':counts[1][0],'wrong':counts[1][1]},'signed_rows':[r for r in rows if r['live'].get('payload') or r['candidate'].get('payload')],'errors':[r for r in rows if r['live'].get('error') or r['candidate'].get('error')]}
