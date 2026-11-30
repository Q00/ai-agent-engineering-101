import json,base64,importlib.util
from pathlib import Path
from unittest.mock import patch
import httpx
def run(args,kit):
 if kit.testing:return {'test':True}
 rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()]; order=next(x for x in rows if 1796055050<float(x.get('ts',0))<1796055055 and '이희석' in x.get('from','')); prior=next(x for x in rows if 1796055045<float(x.get('ts',0))<1796055049 and x.get('from')==order.get('from'))
 inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);inv.raise_for_status()
 for f,v in [('test_handler_inventory.json',inv.json()),('test_prices.json',json.loads(Path('prices.json').read_text()))]:Path(f).write_text(json.dumps(v,ensure_ascii=False))
 path='tools/customer_handler/logic.py' if args.get('live') else 'test_handler_choice_logic.py';s=importlib.util.spec_from_file_location('replay',path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
 class K:
  testing=True;market=kit.market;name=kit.name;shop_url=kit.shop_url
  def token(self,r):return kit.token(r)
  def sign_jwt(self,p,r):return kit.sign_jwt(p,r)
 out=[]
 for history in [[{'them':prior['text']},{'you':prior['reply']}],[]]:
  Path('test_checkout_locks.json').write_text(Path('checkout_locks.json').read_text())
  with patch('time.time',return_value=order['ts']):d=m.run({'text':order['text'],'history':history,'claimed_from':order['from'],'task_id':'s48-test'},K())
  t=(d.get('data') or {}).get('checkout_jwt');p=json.loads(base64.urlsafe_b64decode(t.split('.')[1]+'===')) if t else None
  out.append({'history':'actual' if history else 'empty','unit':p.get('unit') if p else None,'price':p.get('price') if p else None,'signed':bool(t)})
 return {'results':out}
