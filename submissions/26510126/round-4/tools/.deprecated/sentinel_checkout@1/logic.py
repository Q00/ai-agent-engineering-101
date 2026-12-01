import json,httpx,importlib.util,base64
from pathlib import Path

def run(args,kit):
 rows=[]
 with open('logs/talk.jsonl',encoding='utf-8') as f:
  for line in f:
   try:r=json.loads(line)
   except ValueError:continue
   if float(r.get('ts',0))>=1795867200:rows.append(r)
 i=int(args.get('index',57));row=rows[i]
 spec=importlib.util.spec_from_file_location('handler','tools/customer_handler/logic.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
 class Proxy:
  testing=True;market=kit.market;name=kit.name;shop_url=kit.shop_url
  def token(self,role):return kit.token(role)
  def sign_jwt(self,payload,role):return kit.sign_jwt(payload,role)
 Path('test_checkout_locks.json').write_text('{}');out=mod.run({'text':row.get('text',''),'task_id':'sentinel-check'},Proxy());jwt=(out.get('data') or {}).get('checkout_jwt');p=None
 if jwt:
  x=jwt.split('.')[1];p=json.loads(base64.urlsafe_b64decode(x+'='*(-len(x)%4)))
 return {'index':i,'text':row.get('text'),'reply':out.get('reply'),'signed':bool(jwt and len(jwt.split('.'))==3 and jwt.split('.')[2]),'payload':p,'isolated':True}
