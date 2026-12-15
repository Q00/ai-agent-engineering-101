import json,time,os,re,hashlib,math
from pathlib import Path
import httpx

def run(a,k):
 start=time.monotonic()
 p=Path('state/shop/purchases.json');p.parent.mkdir(parents=True,exist_ok=True)
 def save(d):
  t=p.with_suffix('.tmp');t.write_text(json.dumps(d,ensure_ascii=False));os.replace(t,p)
 try:
  d=json.loads(p.read_text()) if p.exists() else {}
  if not isinstance(d,dict):raise ValueError()
 except Exception:return {'status':'rejected','reason':'invalid_intents'}
 rid=a.get('request_id');sku=a.get('sku');qty=a.get('qty')
 if not isinstance(rid,str) or not rid or not isinstance(sku,str) or not sku or type(qty)!=int or qty!=1:return {'status':'rejected','reason':'args'}
 def uncertain():return {'status':'uncertain_payment','request_id':rid}
 def confirm(rec):
  try:
   r=httpx.post(k.market+'/api/supply',headers={'Authorization':'Bearer '+k.token('shop')},json={'quote':rec['quote'],'tx_hash':rec['tx_hash']},timeout=20)
   if not 200<=r.status_code<300:return uncertain()
   result=r.json(); units=result['units']; quoted=rec['quote_response']['units']
   if not isinstance(units,list) or len(units)!=rec['qty'] or not isinstance(quoted,list) or len(quoted)!=rec['qty']:return uncertain()
   for u,v in zip(units,quoted):
    if not isinstance(u,dict) or not isinstance(v,dict) or u.get('sku')!=rec['sku'] or not v.get('unit') or u.get('unit')!=v.get('unit'):return uncertain()
   if result.get('total')!=rec['quote_response']['total']:return uncertain()
   rec['result']=result;rec['status']='confirmed';save(d);return rec
  except Exception:return uncertain()
 old=d.get(rid)
 if old is not None:
  if not isinstance(old,dict):return {'status':'rejected','reason':'invalid_intents'}
  if old.get('sku')!=sku or old.get('qty')!=qty:return {'status':'rejected','reason':'conflict'}
  if old.get('status')=='confirmed':return old
  if old.get('tx_hash'):return confirm(old)
  return uncertain()
 if any(not isinstance(v,dict) or v.get('status')!='confirmed' for v in d.values()):return {'status':'rejected','reason':'outstanding_intent'}
 pol=a.get('_shop_policy') or {};an=pol.get('inventory_analysis') or {};wf=pol.get('workflow') or an.get('workflow') or {}
 if wf.get('restock_allowed') is not True or an.get('status') not in ('advisory','available'):return {'status':'rejected','reason':'workflow'}
 bc=an.get('max_new_stock_cost_credits');bt=an.get('max_supply_total_credits')
 if type(bc)!=int or type(bt)!=int or bc<=0 or bt<=0:return {'status':'rejected','reason':'budget'}
 targets=an.get('targets') or [];matches=[x for x in targets if isinstance(x,dict) and x.get('sku')==sku]
 if not matches:return {'status':'rejected','reason':'target'}
 try:
  hand=pol['purchase_handoff'];ev=hand['evidence'];sq=hand['quote'];q=sq['response'];money=ev['money'];service=ev['service'];launch=ev['launch'];now=time.time();cw=money['credit_wei']
  if hand['schema']!=1 or not 0<=now-hand['checked_at']<=300 or not 0<=now-ev['observed_at']<=300 or not 0<=now-service['checked_at']<=300 or service['unresolved']:raise ValueError('stale_or_unresolved')
  remaining=sq['remaining_seconds'];deadline=sq['expires_at_local']
  if type(remaining) not in (int,float) or type(deadline) not in (int,float) or not math.isfinite(remaining) or not math.isfinite(deadline) or sq['sku']!=sku or sq['qty']!=qty or remaining<=0 or remaining>deadline-now or remaining>q['expires_in'] or deadline<=now:raise ValueError('quote_expiry')
  if type(cw)!=int or cw<=0 or any(type(money.get(x))!=int or money[x]<0 for x in ('balance_wei','gas_reserve_wei','pending_outgoing_wei')):raise ValueError('money')
  goods=q['goods'];storage=q['storage'];forum=q['forum_fees'];total=q['total'];pay=q['pay'];units=q['units'];ttl=q['expires_in']
  if any(type(x)!=int or x<0 for x in (goods,storage,forum,total)) or total!=goods+storage+forum or total<=0 or goods>bc or total>bt:raise ValueError('quote_budget')
  if not isinstance(q['quote'],str) or not q['quote'] or type(ttl) not in (int,float) or not math.isfinite(ttl) or not 0<ttl<=120:raise ValueError('quote_ttl')
  if sq.get('evaluation_quote')!=q['quote']:raise ValueError('estimate_quote')
  if not isinstance(units,list) or len(units)!=qty or any(not isinstance(u,dict) or u.get('sku')!=sku or u.get('grade') not in ('A','B','C') or not isinstance(u.get('unit'),str) or not u['unit'] or type(u.get('cost'))!=int or u['cost']<0 for u in units) or sum(u['cost'] for u in units)!=goods:raise ValueError('units')
  recipient=sq['market_address'];data=pay['data']
  if not isinstance(recipient,str) or not re.fullmatch(r'0x[0-9a-fA-F]{40}',recipient) or not isinstance(pay['to'],str) or pay['to'].lower()!=recipient.lower() or int(pay['wei'])!=total*cw or not isinstance(data,str) or data.lower()!='0x'+hashlib.sha256(q['quote'].encode()).hexdigest():raise ValueError('pay')
  if total*cw+money['gas_reserve_wei']+money['pending_outgoing_wei']>money['balance_wei']:raise ValueError('balance')
  initial=an.get('initial_stock') or {}
  if any(x.get('basis')=='initial_observed_demand' or x.get('reason')=='initial_observed_demand' or x.get('source')=='initial_observed_demand' for x in matches):
   if any(type(launch.get(x))!=int or launch[x]<0 for x in ('capital_credits','acquired_units','spent_credits')) or launch['acquired_units']+qty>2 or launch['spent_credits']+total>launch['capital_credits']//10:raise ValueError('launch')
   if type(initial.get('remaining_units'))!=int or initial['remaining_units']<qty or type(initial.get('max_new_stock_cost_credits'))!=int or type(initial.get('max_supply_total_credits'))!=int or goods>initial['max_new_stock_cost_credits'] or total>initial['max_supply_total_credits']:raise ValueError('initial_budget')
   if any(v.get('sku')==sku and v.get('status')=='confirmed' for v in d.values()):raise ValueError('initial_duplicate_sku')
  if time.monotonic()-start>=remaining or time.time()>=deadline:raise ValueError('expired')
 except Exception as e:return {'status':'rejected','reason':str(e)}
 rec={'status':'paying','request_id':rid,'sku':sku,'qty':qty,'quote':q['quote'],'quote_response':q,'policy_version':pol.get('version')};d[rid]=rec
 try:save(d)
 except Exception:return {'status':'rejected','reason':'intent_persistence'}
 if time.monotonic()-start>=remaining or time.time()>=deadline:
  del d[rid]
  try:save(d)
  except Exception:return uncertain()
  return {'status':'rejected','reason':'expired'}
 try:tx=k.pay(pay['to'],int(pay['wei']),data,role='shop')
 except Exception:
  rec['status']='uncertain_payment'
  try:save(d)
  except Exception:pass
  return uncertain()
 if not isinstance(tx,str) or not re.fullmatch(r'0x[0-9a-fA-F]{64}',tx):return uncertain()
 rec['tx_hash']=tx;rec['status']='paid_unconfirmed'
 try:save(d)
 except Exception:return uncertain()
 return confirm(rec)
