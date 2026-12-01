import json,time,math,base64,importlib.util
from pathlib import Path
from unittest.mock import patch
import httpx
def test(run,kit):
 snap=json.loads(Path('test_checkout_snapshot.json').read_text());labels=json.loads(Path('test_o42_manual.json').read_text());rows=snap['rows'];assert len(labels)>=len(rows)
 spec=importlib.util.spec_from_file_location('live','tools/customer_handler/logic.py');live=importlib.util.module_from_spec(spec);spec.loader.exec_module(live)
 class K:
  testing=True;market=kit.market;name=kit.name;shop_url=kit.shop_url
  def token(self,r):return 'stub'
  def sign_jwt(self,p,r):return 'x.'+base64.urlsafe_b64encode(json.dumps(p).encode()).decode().rstrip('=')+'.x'
 def put(path,obj):Path(path).write_text(json.dumps(obj,ensure_ascii=False))
 def fresh():
  put('test_handler_inventory.json',snap['inventory']);put('test_prices.json',snap['prices']);put('test_checkout_locks.json',snap['locks'])
 units={u['unit']:u for u in snap['inventory']['units']};results={};details={}
 for name,fn in [('live',live.run),('candidate',run)]:
  c={'right':0,'wrong':0,'missed':0};dd=[]
  for i,row in enumerate(rows):
   fresh();start=time.monotonic();out=fn({'text':row.get('text',''),'task_id':'test'},K());elapsed=time.monotonic()-start;tok=(out.get('data') or {}).get('checkout_jwt');label=labels[str(i)];right=False
   if tok:
    v=json.loads(base64.urlsafe_b64decode(tok.split('.')[1]+'==='));u=units.get(v.get('unit'),{});price=v.get('price');expiry=u.get('expires_at');urgent=snap['prices'].get('_urgent_units',{}).get(u.get('unit'));floor=isinstance(price,int) and isinstance(u.get('cost'),(int,float)) and (price>=math.ceil((u['cost']+210)/.99) or isinstance(expiry,(int,float)) and 0<expiry-time.time()<=43200 and price==urgent and price*99>21000);locks=json.loads(Path('test_checkout_locks.json').read_text());right=bool(label['decision']=='buy' and u.get('sku') in label['skus'] and v.get('item')==u.get('sku') and u.get('unit') not in snap['locks'] and u.get('unit') not in snap['held'] and floor and isinstance(expiry,(int,float)) and expiry>time.time() and v.get('claim')==u.get('grade') and v.get('cert')==u.get('cert') and locks.get(u.get('unit'),[None])[0]==v.get('id') and {k:x for k,x in locks.items() if k!=u.get('unit')}==snap['locks'] and elapsed<20)
    if i==163:right=right and u.get('unit')=='u-1e791be14aa2' and price>=math.ceil((4380+210)/.99)
    c['right' if right else 'wrong']+=1;dd.append({'index':i,'right':right,'unit':u.get('unit'),'price':price})
   if label['decision']=='buy' and not right:c['missed']+=1
  results[name]=c;details[name]=dd
 put('test_o45_forge_results.json',{'counts':results,'details':details,'rows':len(rows),'frozen_at':snap['frozen_at']});assert results['candidate']['wrong']==0 and results['candidate']['right']>=1,results;assert any(x['index']==163 and x['right'] for x in details['candidate']),details
