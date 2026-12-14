import json,os,time,httpx
from decimal import Decimal
STATE='sales_state.json';LOG='sales_transactions.jsonl'
def load():
 if not os.path.exists(STATE):return {'orders':{}}
 with open(STATE,encoding='utf-8') as f:return json.load(f)
def save(x):
 with open(STATE,'w',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2)
def log(x):
 with open(LOG,'a',encoding='utf-8') as f:f.write(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n')
def integer(x):
 if isinstance(x,bool):raise ValueError('invalid integer')
 return int(Decimal(str(x)))
def run(a,kit):
 op=a.get('op');oid=a.get('order_id')
 if not oid:return {'ok':False,'error':'order_id required'}
 s=load();o=s['orders'].get(oid)
 if op=='quote':
  if o:return {'ok':False,'error':'duplicate order_id'}
  p=integer(a.get('price'));c=integer(a.get('cost',0));e=integer(a.get('extra_cost',0));b=integer(a.get('market_fee_bps',100));n=integer(a.get('network_fee_credits',420))//2
  if p<=0 or c<0 or e<0:return {'ok':False,'error':'invalid amount'}
  fee=p*b//10000;rec=p-fee-n;profit=rec-c-e
  if a.get('inventory_available') is False:return {'ok':False,'error':'no inventory'}
  if profit<0 and not a.get('allow_loss',False):return {'ok':False,'error':'loss_expected','expected_profit':profit}
  o={'order_id':oid,'sku':a.get('sku'),'buyer':a.get('buyer'),'price':p,'cost':c,'extra_cost':e,'market_fee':fee,'network_fee':n,'seller_receive':rec,'expected_profit':profit,'status':'quoted','created_at':int(time.time())};s['orders'][oid]=o;save(s);log({'type':'quote','order_id':oid});return {'ok':True,'order':o}
 if not o:return {'ok':False,'error':'unknown order_id'}
 if op=='sell':
  if o['status']!='quoted':return {'ok':False,'error':'not sellable','status':o['status']}
  o['status']='sold';save(s);log({'type':'sale','order_id':oid});return {'ok':True,'status':'sold'}
 if op=='settle':
  if o['status'] in ('settled','simulated'):return {'ok':False,'error':'duplicate settlement'}
  if o['status'] not in ('sold','quoted'):return {'ok':False,'error':'not settleable','status':o['status']}
  order=a.get('order');cm=a.get('checkout_mandate');pm=a.get('payment_mandate');sig=a.get('buyer_signature')
  if not isinstance(order,dict) or str(order.get('id',order.get('order_id'))) != oid:return {'ok':False,'error':'order binding invalid'}
  if isinstance(cm,str) and cm.strip():cm={'id':cm.strip()[:32],'checkout_jwt':cm.strip(),'order_id':oid}
  elif isinstance(cm,dict) and not cm.get('id') and (cm.get('checkout_jwt') or cm.get('jwt') or cm.get('token')):
   tok=cm.get('checkout_jwt') or cm.get('jwt') or cm.get('token');cm=dict(cm,id=str(tok)[:32],order_id=cm.get('order_id',oid))
  if not isinstance(cm,dict) or not cm.get('id') or cm.get('order_id',oid)!=oid:return {'ok':False,'error':'checkout mandate binding invalid'}
  if not isinstance(pm,dict) or not pm.get('tx_hash') or not pm.get('fee_tx_hash'):return {'ok':False,'error':'payment mandate incomplete'}
  if not isinstance(sig,str) or len(sig)<16:return {'ok':False,'error':'buyer_signature required'}
  payload={'order':order,'checkout_mandate':cm,'payment_mandate':pm,'buyer_signature':sig}
  if kit.testing:
   result={'status':'simulated','order_id':oid};o['status']='simulated'
  else:
   body=dict(payload,checkout_jwt=kit.sign_jwt(payload,'shop'));r=httpx.post(kit.market+'/api/settle',json=body,timeout=20);result=r.json()
   if r.status_code>=400:return {'ok':False,'error':'market_settle_failed','result':result}
   o['status']='settled'
  o['settlement']=result;save(s);log({'type':'settlement','order_id':oid,'result':result});return {'ok':True,'status':o['status'],'result':result}
 if op=='status':return {'ok':True,'order':o}
 if op=='refund':
  if o.get('refund_status'):return {'ok':False,'error':'duplicate refund'}
  if o['status'] not in ('settled','simulated'):return {'ok':False,'error':'not refundable'}
  amt=integer(a.get('refund_amount',o['price']))
  if amt<=0 or amt>o['price']:return {'ok':False,'error':'invalid refund amount'}
  o['refund_status']='pending';o['refund_amount']=amt;save(s);log({'type':'refund_request','order_id':oid,'amount':amt});return {'ok':True,'status':'pending','amount':amt}
 return {'ok':False,'error':'unknown op'}
