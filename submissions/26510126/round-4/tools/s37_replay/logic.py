import json,importlib.util
from pathlib import Path
import httpx

def run(args,kit):
 q=lambda p:json.loads(Path(p).read_text()); r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status(); inv=r.json(); prices=q('prices.json'); locks=q('checkout_locks.json'); path='tools/customer_handler/logic.py' if args.get('live') else 'test_handler_choice_logic.py'; s=importlib.util.spec_from_file_location('replay',path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
 class K:
  testing=True;name=kit.name;shop_url=kit.shop_url;market=kit.market
  def sign_jwt(self,p,r):return 'stub'
 rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()];rows=[x for x in rows if float(x.get('ts',0))>=1795867200]; bad=[]; target=[]
 for i,row in enumerate(rows):
  for p,o in [('test_handler_inventory.json',inv),('test_prices.json',prices),('test_checkout_locks.json',locks)]:Path(p).write_text(json.dumps(o,ensure_ascii=False))
  text=row.get('text','');out=m.run({'text':text,'task_id':'replay'},K());reply=out.get('reply','');
  if '쌀' not in text and '쌀' in reply:bad.append({'index':i,'text':text,'reply':reply})
  if abs(float(row.get('ts',0))-1796018261.8)<.1:target.append({'index':i,'text':text,'reply':reply})
 return {'total':len(rows),'rice_count':len(bad),'rice_rows':bad,'target':target}