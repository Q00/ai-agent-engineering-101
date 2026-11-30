from pathlib import Path
def run(args,kit):
 s='''import json,time,base64,math,importlib.util
from pathlib import Path
from unittest.mock import patch
import httpx
def test(run,kit):
 read=lambda p:json.loads(Path(p).read_text()); r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=7); r.raise_for_status(); inv=r.json(); units={u['unit']:u for u in inv['units']}; prices=read('prices.json'); locks=read('checkout_locks.json'); held=read('archive/gen1-20261128/cutover.json')['held']; labels=read('test_o18_labels.json'); rows=[json.loads(x) for x in Path('logs/talk.jsonl').read_text().splitlines() if x.strip()]; rows=[x for x in rows if float(x.get('ts',0))>=1795867200]; assert len(rows)>=117
 spec=importlib.util.spec_from_file_location('live','tools/customer_handler/logic.py'); live=importlib.util.module_from_spec(spec); spec.loader.exec_module(live)
 class K:
  testing=True; market=kit.market; name=kit.name; shop_url=kit.shop_url
  def token(self,role): return 'stub'
  def sign_jwt(self,payload,role): return 'x.'+base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')+'.x'
 counts={'live':[0,0],'candidate':[0,0]}
 with patch.object(httpx,'get',return_value=r):
  for i,row in enumerate(rows):
   lab=labels.get(str(i),[]); accepted=[lab] if isinstance(lab,str) else lab
   for name,fn in [('live',live.run),('candidate',run)]:
    for path,obj in [('test_handler_inventory.json',inv),('test_prices.json',prices),('test_checkout_locks.json',locks)]: Path(path).write_text(json.dumps(obj))
    start=time.monotonic(); out=fn({'text':row.get('text',''),'task_id':'forge-replay'},K()); elapsed=time.monotonic()-start; tok=(out.get('data') or {}).get('checkout_jwt'); updated=read('test_checkout_locks.json')
    if not tok: assert updated==locks; continue
    p=json.loads(base64.urlsafe_b64decode(tok.split('.')[1]+'===')); u=units.get(p.get('unit'),{}); exp=u.get('expires_at'); cost=u.get('cost'); valid=bool(i in {21,22,57,62,85,90,99,104,108,111,114} and u and p.get('item') in accepted and u.get('sku')==p.get('item') and p['unit'] not in locks and p['unit'] not in held and isinstance(cost,(int,float)) and p.get('price',0)>=math.ceil((cost+210)/.99) and ((isinstance(exp,(int,float)) and exp>time.time()) or (u.get('kind')=='goods' and exp is None)) and p.get('claim')==u.get('grade') and p.get('cert')==u.get('cert') and updated.get(p['unit'],[None])[0]==p.get('id') and {k:v for k,v in updated.items() if k!=p['unit']}==locks and elapsed<20)
    if i==62: valid=valid and '배추김치' in u.get('name','') and '총각김치' not in u.get('name','') and '2kg' in u.get('name','')
    if i==99: valid=valid and '907g' in u.get('name','') and '1통' in u.get('name','')
    if i==114: valid=valid and '찌개용' in u.get('name','') and '돼지고기' in u.get('name','') and '1kg' in u.get('name','') and '튀김소보로' in out.get('reply','')
    counts[name][0 if valid else 1]+=1
 print({'lines':len(rows),'counts':counts}); assert counts['candidate'][0]>=max(1,counts['live'][0]) and counts['candidate'][1]==0,counts
'''
 Path('test_handler_choice_test.py').write_text(s); return {'length':len(s)}
