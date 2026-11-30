import json,base64,importlib.util
from pathlib import Path
import httpx
def run(args,kit):
 if kit.testing:return {'test':True}
 rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()]; rows=[x for x in rows if 1796055045<float(x.get('ts',0))<1796055054];
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7);r.raise_for_status(); inv=r.json()
 for f,v in [('test_handler_inventory.json',inv),('test_prices.json',json.loads(Path('prices.json').read_text())),('test_checkout_locks.json',json.loads(Path('checkout_locks.json').read_text()))]:Path(f).write_text(json.dumps(v))
 spec=importlib.util.spec_from_file_location('candidate','test_handler_choice_logic.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 class K:
  testing=True;market=kit.market;name=kit.name;shop_url=kit.shop_url
  def token(self,r):return 'stub'
  def sign_jwt(self,p,r):return 'x.'+base64.urlsafe_b64encode(json.dumps(p).encode()).decode().rstrip('=')+'.x'
 out=[]
 for i,x in enumerate(rows):
  Path('test_checkout_locks.json').write_text(Path('checkout_locks.json').read_text()); history=[{'role':'assistant','text':rows[i-1].get('reply','')}] if i else []
  d=m.run({'text':x.get('text',''),'history':history,'task_id':'s47'},K());t=(d.get('data') or {}).get('checkout_jwt');payload=json.loads(base64.urlsafe_b64decode(t.split('.')[1]+'===')) if t else None
  out.append({'ts':x.get('ts'),'text':x.get('text'),'original_reply':x.get('reply'),'reply':d.get('reply'),'payload':payload})
 return out