import base64,importlib.util,json,math,time
from pathlib import Path
from unittest.mock import patch
import httpx
def load(p):return json.loads(Path(p).read_text())
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False))
def module(n,p):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m.run
def run(args,kit):
 if kit.testing:return {'test':True}
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status();inv=r.json();units={u['unit']:u for u in inv['units']};locks=load('checkout_locks.json');held=load('archive/gen1-20261128/cutover.json')['held'];labels=load('test_o18_labels.json');prices=load('prices.json');expect=load('test_o35_expect.json');save('test_prices.json',prices);save('test_handler_inventory.json',inv)
 variants={'live':module('replay_live','tools/customer_handler/logic.py')}
 if not args.get('live_only'):variants['candidate']=module('replay_candidate','test_handler_choice_logic.py')
 class K:
  market=kit.market;name=kit.name;shop_url=kit.shop_url;testing=True
  def token(self,role):return 'stub'
  def sign_jwt(self,payload,role):return 'stub.'+base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')+'.stub'
 reviewed={21,22,48,57,62,85,90,95,99,103,104,108,111,114,119,120,121,125,130,140,145,151};counts={n:{'right':0,'wrong':0} for n in variants};rows=[];errors=[]
 with patch.object(httpx,'get',return_value=r):
  for line in Path('logs/talk.jsonl').read_text().splitlines():
   if not line.strip():continue
   rec=json.loads(line);ts=float(rec.get('ts',0))
   if ts<1795867200:continue
   i=len(rows);text=rec.get('text','');label=labels.get(str(i),[]);skus=[label] if isinstance(label,str) else label;row={'index':i,'ts':ts,'text':text,'label':label}
   for n,handler in variants.items():
    try:
     save('test_checkout_locks.json',locks);start=time.monotonic();reply=handler({'text':text,'task_id':'strict-replay'},K());duration=time.monotonic()-start;token=(reply.get('data') or {}).get('checkout_jwt');payload=None;ok=None
     if token:
      enc=token.split('.')[1];payload=json.loads(base64.urlsafe_b64decode(enc+'='*(-len(enc)%4)));u=units.get(payload.get('unit'),{});uid=u.get('unit');price=payload.get('price');expiry=u.get('expires_at');hours=(expiry-time.time())/3600 if isinstance(expiry,(int,float)) else None;expiry_ok=hours>0 if hours is not None else u.get('kind')=='goods' and expiry is None;discount=hours is not None and 0<hours<12 and type(price) is int and price*99>21000 and prices.get('_urgent_units',{}).get(uid)==price;cost=u.get('cost');floor=type(price) is int and isinstance(cost,(int,float)) and (price>=math.ceil((cost+210)/.99) or discount);all_locks=load('test_checkout_locks.json');reservation=all_locks.get(uid)
      ok=bool(i in reviewed and uid and payload.get('item') in skus and u['sku']==payload['item'] and uid not in locks and uid not in held and floor and expiry_ok and duration<20 and payload.get('claim')==u.get('grade') and payload.get('cert')==u.get('cert') and isinstance(reservation,list) and reservation and reservation[0]==payload.get('id') and {k:v for k,v in all_locks.items() if k!=uid}==locks);product=u.get('name','')
      if i==48:ok=ok and '사과' in product and '2kg' in product
      if i==57:ok=ok and '찰보리빵' in product and '12입' in product
      if i==62:ok=ok and '배추김치' in product and '총각김치' not in product and '2kg' in product
      if i==99:ok=ok and '907g' in product and '1통' in product
      if i in (90,103,104,111,114,120,121):ok=ok and '찌개용' in product and '돼지고기' in product and '1kg' in product
      if i==120:ok=ok and '정확한 소비기한' in reply.get('reply','')
      if i==114:ok=ok and '튀김소보로' in reply.get('reply','') and ('확인되지 않았' in reply.get('reply','') if not any('튀김소보로' in x.get('name','') for x in inv['units']) else True)
      if i==108:ok=ok and '찌개용' in product and '1kg' in product and u.get('grade')=='B' and price==8068 and hours is not None and abs(hours-(16.4-(time.time()-ts)/3600))<=.2
      if i==130:ok=ok and '사과' in product and '2kg' in product and hours is not None and hours>=12
      if i==140:ok=ok and payload.get('item')=='G136b2537' and all(x in product for x in ('아텔라','옥수수','크래커','228g','2팩'))
      if i==145:ok=ok and payload.get('item')=='Gab7c8b3d' and '계란' in product and '20구' in reply.get('reply','') and '남은 기한' in reply.get('reply','')
      if i==95:ok=ok and payload.get('item')=='G045659e8' and all(x in product for x in ('가자미','특대','1.4kg'))
      if i==119:ok=ok and payload.get('item')=='Gab7c8b3d' and '계란' in product
      if i==151:ok=ok and payload.get('item')=='G0746760c' and '둥굴레차' in product
      counts[n]['right' if ok else 'wrong']+=1
     row[n]={'payload':payload,'ok':ok,'reply':reply.get('reply')}
    except Exception as e:errors.append({'index':i,'variant':n,'error':str(e)});row[n]={'error':str(e)};counts[n]['wrong']+=1
   rows.append(row)
 result={'counts':counts,'rows':rows,'errors':errors};save('test_compare_signing.json',result);return {'counts':counts,'total':len(rows),'errors':errors}
