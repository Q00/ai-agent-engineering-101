import json,time,os,re
from pathlib import Path
import httpx

def run(a,k):
 p=Path('state/shop/purchases.json');p.parent.mkdir(parents=True,exist_ok=True)
 def save(d):
  t=p.with_suffix('.tmp');t.write_text(json.dumps(d,ensure_ascii=False));os.replace(t,p)
 try:d=json.loads(p.read_text()) if p.exists() else {}
 except Exception:return {'status':'rejected','reason':'invalid_intents'}
 rid=a.get('request_id');sku=a.get('sku');qty=a.get('qty')
 if not isinstance(rid,str) or not rid or not isinstance(sku,str) or not sku or type(qty)!=int or qty!=1:return {'status':'rejected','reason':'args'}
 old=d.get(rid)
 if old:
  if old.get('sku')!=sku or old.get('qty')!=qty:return {'status':'rejected','reason':'conflict'}
  if old.get('status')=='confirmed':return old
  if old.get('tx_hash'):
   try:
    r=httpx.post(k.market+'/api/supply',headers={'Authorization':'Bearer '+k.token('shop')},json={'quote':old['quote'],'tx_hash':old['tx_hash']},timeout=20)
    if r.status_code<300:old['result']=r.json();old['status']='confirmed';save(d);return old
   except Exception:pass
  return {'status':'uncertain_payment','request_id':rid}
 if any(not isinstance(v,dict) or v.get('status')!='confirmed' for v in d.values()):return {'status':'rejected','reason':'outstanding_intent'}
 pol=a.get('_shop_policy') or {};an=pol.get('inventory_analysis') or {};wf=pol.get('workflow') or an.get('workflow') or {}
 if wf.get('restock_allowed') is not True or an.get('status') not in ('advisory','available'):return {'status':'rejected','reason':'workflow'}
 bc=an.get('max_new_stock_cost_credits');bt=an.get('max_supply_total_credits')
 if type(bc)!=int or type(bt)!=int or bc<=0 or bt<=0:return {'status':'rejected','reason':'budget'}
 targets=an.get('targets') or [];matches=[x for x in targets if isinstance(x,dict) and x.get('sku')==sku]
 if not matches:return {'status':'rejected','reason':'target'}
 start=time.monotonic()
 try:
  hand=pol['purchase_handoff'];ev=hand['evidence'];sq=hand['quote'];q=sq['response'];money=ev['money'];service=ev['service'];launch=ev['launch'];now=time.time();cw=money['credit_wei']
  if hand['schema']!=1 or not 0<=now-hand['checked_at']<=300 or not 0<=now-ev['observed_at']<=300 or not 0<=now-service['checked_at']<=300 or service['unresolved']:raise ValueError('stale_or_unresolved')
  if sq['sku']!=sku or sq['qty']!=qty or sq['remaining_seconds']<=0 or sq['remaining_seconds']>q['expires_in'] or sq['expires_at_local']<=now:raise ValueError('quote_expiry')
  if type(cw)!=int or cw<=0 or any(type(money.get(x))!=int or money[x]<0 for x in ('balance_wei','gas_reserve_wei','pending_outgoing_wei')):raise ValueError('money')
  goods=q['goods'];storage=q['storage'];forum=q['forum_fees'];total=q['total'];pay=q['pay'];units=q['units'];ttl=q['expires_in']
  if any(type(x)!=int or x<0 for x in (goods,storage,forum,total)) or total!=goods+storage+forum or total<=0 or goods>bc or total>bt:raise ValueError('quote_budget')
  if not isinstance(q['quote'],str) or not q['quote'] or type(ttl) not in (int,float) or not 0<ttl<=120:raise ValueError('quote_ttl')
  if not isinstance(units,list) or len(units)!=qty or any(not isinstance(u,dict) or u.get('sku')!=sku or u.get('grade') not in ('A','B','C') for u in units):raise ValueError('units')
  recipient=sq['market_address'];data=pay['data']
  if not isinstance(recipient,str) or not re.fullmatch(r'0x[0-9a-fA-F]{40}',recipient) or pay['to'].lower()!=recipient.lower() or int(pay['wei'])!=total*cw or not isinstance(data,str) or not re.fullmatch(r'0x[0-9a-fA-F]{64}',data):raise ValueError('pay')
  if total*cw+money['gas_reserve_wei']+money['pending_outgoing_wei']>money['balance_wei']:raise ValueError('balance')
  initial=an.get('initial_stock') or {}
  if any(x.get('basis')=='initial_observed_demand' or x.get('reason')=='initial_observed_demand' or x.get('source')=='initial_observed_demand' for x in matches):
   if any(type(launch.get(x))!=int or launch[x]<0 for x in ('capital_credits','acquired_units','spent_credits')) or launch['acquired_units']+qty>2 or launch['spent_credits']+total>launch['capital_credits']//10:raise ValueError('launch')
   if type(initial.get('remaining_units'))!=int or initial['remaining_units']<qty or goods>initial.get('max_new_stock_cost_credits',0) or total>initial.get('max_supply_total_credits',0):raise ValueError('initial_budget')
   if any(v.get('sku')==sku and v.get('status')=='confirmed' for v in d.values()):raise ValueError('initial_duplicate_sku')
  basis=ev.get('catalog',{}).get(sku,{}).get('estimate_basis',{})
  if basis.get('quote')!=q['quote']:raise ValueError('estimate_quote')
  if time.monotonic()-start>=sq['remaining_seconds']:raise ValueError('expired')
 except Exception as e:return {'status':'rejected','reason':str(e)}
 rec={'status':'paying','request_id':rid,'sku':sku,'qty':qty,'quote':q['quote'],'quote_response':q,'policy_version':pol.get('version')};d[rid]=rec;save(d)
 try:tx=k.pay(pay['to'],int(pay['wei']),data,role='shop')
 except Exception:rec['status']='uncertain_payment';save(d);return {'status':'uncertain_payment','request_id':rid}
 rec['tx_hash']=tx;rec['status']='paid_unconfirmed';save(d)
 try:
  c=httpx.post(k.market+'/api/supply',headers={'Authorization':'Bearer '+k.token('shop')},json={'quote':q['quote'],'tx_hash':tx},timeout=20)
  if c.status_code>=300:return {'status':'uncertain_payment','request_id':rid}
  rec['result']=c.json();rec['status']='confirmed';save(d);return rec
 except Exception:return {'status':'uncertain_payment','request_id':rid}
