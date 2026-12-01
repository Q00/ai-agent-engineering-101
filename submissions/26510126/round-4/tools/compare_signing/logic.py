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
 snap=load('test_checkout_snapshot.json'); inv=snap['inventory'];units={u['unit']:u for u in inv['units']};locks=snap['locks'];held=snap['held'];prices=snap['prices']; labels=load('test_o42_manual.json');rows=snap['rows'];assert len(rows)==159 and len(labels)==159
 save('test_prices.json',prices);save('test_handler_inventory.json',inv)
 variants={'live':module('replay_live','tools/customer_handler/logic.py')}
 if not args.get('live_only'):variants['candidate']=module('replay_candidate','test_handler_choice_logic.py')
 class K:
  market=kit.market;name=kit.name;shop_url=kit.shop_url;testing=True
  def token(self,role):return 'stub'
  def sign_jwt(self,payload,role):return 'stub.'+base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')+'.stub'
 class R:
  def json(self):return inv
  def raise_for_status(self):pass
 counts={n:{'right':0,'wrong':0,'missed':0} for n in variants};results=[];hist={}
 with patch.object(httpx,'get',return_value=R()):
  for i,rec in enumerate(rows):
   label=labels[str(i)];who=rec.get('from','');history=hist.get(who,[])[-20:];row={'index':i,'text':rec.get('text',''),'label':label,'history':history}
   for n,handler in variants.items():
    try:
     save('test_checkout_locks.json',locks);start=time.monotonic();reply=handler({'text':rec.get('text',''),'history':history,'claimed_from':who,'task_id':'strict-replay'},K());elapsed=time.monotonic()-start;token=(reply.get('data') or {}).get('checkout_jwt');payload=None;ok=False
     if token:
      enc=token.split('.')[1];payload=json.loads(base64.urlsafe_b64decode(enc+'='*(-len(enc)%4)));u=units.get(payload.get('unit'),{});uid=u.get('unit');price=payload.get('price');expiry=u.get('expires_at');hours=(expiry-snap['frozen_at'])/3600 if isinstance(expiry,(int,float)) else None;cost=u.get('cost');discount=hours is not None and 0<hours<12 and type(price) is int and price*99>21000 and prices.get('_urgent_units',{}).get(uid)==price;floor=type(price) is int and isinstance(cost,(int,float)) and (price>=math.ceil((cost+210)/.99) or discount);newlocks=load('test_checkout_locks.json');reservation=newlocks.get(uid)
      ok=bool(label['decision']=='buy' and uid and u.get('sku') in label['skus'] and payload.get('item')==u.get('sku') and uid not in locks and uid not in held and floor and (hours is not None and hours>0 or u.get('kind')=='goods' and expiry is None) and elapsed<20 and payload.get('claim')==u.get('grade') and payload.get('cert')==u.get('cert') and isinstance(reservation,list) and reservation and reservation[0]==payload.get('id') and {k:v for k,v in newlocks.items() if k!=uid}==locks)
      counts[n]['right' if ok else 'wrong']+=1
     if label['decision']=='buy' and not ok:counts[n]['missed']+=1
     row[n]={'payload':payload,'ok':ok if token else None,'reply':reply.get('reply'),'elapsed':elapsed}
    except Exception as e:
     counts[n]['wrong']+=1
     if label['decision']=='buy':counts[n]['missed']+=1
     row[n]={'error':repr(e)}
   hist.setdefault(who,[]).extend([{'them':rec.get('text','')},{'you':rec.get('reply','')}]);results.append(row)
 save('test_compare_signing.json',{'counts':counts,'rows':results,'frozen_at':snap['frozen_at']});return {'counts':counts,'total':len(rows),'history_basis':'same sender, previous 20 message turns; original records have no task ids','warning':'SKU 라벨만으로 모든 개별 조건 검증 불가; 수기 점검 필요'}
