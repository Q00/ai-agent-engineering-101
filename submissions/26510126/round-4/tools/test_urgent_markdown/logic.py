import json,importlib.util,httpx
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
def run(args,kit):
 if kit.testing:return {'sandbox':True}
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();inv=r.json();inv['units']=[u for u in inv['units'] if u.get('sku')!=args.get('omit_sku')]
 s=importlib.util.spec_from_file_location('candidate','test_handler_choice_logic.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
 logs=list(Path('logs/talk.jsonl').open(encoding='utf-8'));out=[]
 for i in args.get('lines',[]):
  Path('test_prices.json').write_text(Path('prices.json').read_text());Path('test_checkout_locks.json').write_text(Path('checkout_locks.json').read_text());row=json.loads(logs[i-1]);signed=[]
  stub=SimpleNamespace(market=kit.market,name=kit.name,shop_url=kit.shop_url,testing=True,token=lambda role:'stub',sign_jwt=lambda payload,role:signed.append(payload) or 'stub')
  with patch.object(httpx,'get',return_value=SimpleNamespace(raise_for_status=lambda:None,json=lambda:inv)):
   result=m.run({'text':row['text'],'task_id':'test'},stub)
  out.append({'line':i,'result':result,'signed':signed})
 return {'rows':out}
