import json,time,base64,math,importlib.util
from pathlib import Path
import httpx
from unittest.mock import patch

def test(run,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7); r.raise_for_status(); inv=r.json(); units={x['unit']:x for x in inv['units']}; prices=json.loads(Path('prices.json').read_text()); locks=json.loads(Path('checkout_locks.json').read_text()); held=json.loads(Path('archive/gen1-20261128/cutover.json').read_text())['held']; labels=json.loads(Path('test_o18_labels.json').read_text()); rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()]; rows=[x for x in rows if float(x.get('ts',0))>=1795867200]; assert len(rows)>=109
 spec=importlib.util.spec_from_file_location('live_handler','tools/customer_handler/logic.py'); live=importlib.util.module_from_spec(spec); spec.loader.exec_module(live)
 class K:
  testing=True; market=kit.market; name=kit.name; shop_url=kit.shop_url
  def token(self,role): return 'stub'
  def sign_jwt(self,payload,role): return 'stub.'+base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')+'.stub'
 counts={'live':[0,0],'candidate':[0,0]}; signed=[]
 with patch.object(httpx,'get',return_value=r):
  for i,row in enumerate(rows):
   lab=labels.get(str(i),[]); accepted=[lab] if isinstance(lab,str) else lab
   for name,fn in [('live',live.run),('candidate',run)]:
    for path,obj in [('test_handler_inventory.json',inv),('test_prices.json',prices),('test_checkout_locks.json',locks)]: Path(path).write_text(json.dumps(obj))
    start=time.monotonic(); out=fn({'text':row.get('text',''),'task_id':'forge-replay'},K()); elapsed=time.monotonic()-start; tok=(out.get('data') or {}).get('checkout_jwt'); updated=json.loads(Path('test_checkout_locks.json').read_text())
    if not tok: assert updated==locks; continue
    p=json.loads(base64.urlsafe_b64decode(tok.split('.')[1]+'===')); u=units.get(p.get('unit'),{}); exp=u.get('expires_at'); cost=u.get('cost'); valid=bool(i in {21,22,57,62,85,90,99,104,108,111} and u and p.get('item') in accepted and u.get('sku')==p.get('item') and p['unit'] not in locks and p['unit'] not in held and isinstance(cost,(int,float)) and p.get('price',0)>=math.ceil((cost+210)/.99) and ((isinstance(exp,(int,float)) and exp>time.time()) or (u.get('kind')=='goods' and exp is None)) and p.get('claim')==u.get('grade') and p.get('cert')==u.get('cert') and updated.get(p['unit'],[None])[0]==p.get('id') and {k:v for k,v in updated.items() if k!=p['unit']}==locks and elapsed<20)
    if i==99: valid=valid and '907g' in u.get('name','') and '1통' in u.get('name','')
    counts[name][0 if valid else 1]+=1; signed.append((name,i,valid))
 print({'lines':len(rows),'counts':counts,'signed':signed}); assert counts['candidate'][0]>=max(1,counts['live'][0]) and counts['candidate'][1]==0,counts
