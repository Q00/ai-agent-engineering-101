import json,httpx,importlib.util,base64
from pathlib import Path
def run(args,kit):
 rows=[json.loads(x) for x in open('logs/talk.jsonl',encoding='utf-8') if x.strip()]
 rows=[r for r in rows if float(r.get('ts',0))>=1795867200]
 i=int(args.get('index',57)); text=args.get('text',rows[i].get('text',''))
 s=importlib.util.spec_from_file_location('handler','tools/customer_handler/logic.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
 class Proxy:
  testing=True;market=kit.market;name=kit.name;shop_url=kit.shop_url
  def token(self,role):return kit.token(role)
  def sign_jwt(self,payload,role):return kit.sign_jwt(payload,role)
 Path('test_checkout_locks.json').write_text('{}');out=m.run({'text':text,'task_id':'sentinel-check'},Proxy());jwt=(out.get('data') or {}).get('checkout_jwt');p=None
 if jwt:
  x=jwt.split('.')[1];p=json.loads(base64.urlsafe_b64decode(x+'='*(-len(x)%4)))
 return {'index':i,'text':text,'reply':out.get('reply'),'signed':bool(jwt and len(jwt.split('.'))==3 and jwt.split('.')[2]),'payload':p,'isolated':True}
