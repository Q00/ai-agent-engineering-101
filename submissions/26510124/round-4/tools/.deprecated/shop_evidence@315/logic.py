import json,time,hashlib
from pathlib import Path
import httpx

def run(args,kit):
 d=Path('state/shop'); now=int(time.time()); ep=d/'evidence.json'; rp=d/'evidence_raw.json'
 try:
  e=json.loads(ep.read_text()); raw=json.loads(rp.read_text()); reservations=json.loads((d/'reservations.json').read_text())
  if not all(isinstance(x,dict) for x in (e,raw,reservations)): raise ValueError('invalid stored observation or reservations')
 except Exception as ex: return {'status':'incomplete','errors':['local evidence: '+str(ex)]}
 rpc=(raw.get('raw',{}).get('chain') or {}).get('rpc'); checks=[]; incidents=[]; errs=[]
 def call(method,params):
  r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':method,'params':params},timeout=12); r.raise_for_status(); o=r.json()
  if not isinstance(o,dict) or o.get('error') or o.get('result') is None: raise ValueError('invalid RPC response: '+str(o))
  return o
 raw['rpc_wallet']=kit.address('shop')
 for tag in ('latest','pending'):
  key='rpc_nonce_'+tag
  raw.pop(key,None)
  try:
   if rpc!='https://rpc-testnet.maroo.io': raise ValueError('rpc unavailable or unapproved')
   o=call('eth_getTransactionCount',[kit.address('shop'),tag]); int(o['result'],16); raw[key]=o
  except Exception as ex: errs.append('nonce '+tag+': '+str(ex))
 for unit,r in reservations.items():
  if not isinstance(r,dict): incidents.append({'id':str(unit),'kind':'tool_failure'}); continue
  if r.get('state') not in ('reserved','uncertain','paid'): continue
  jwt=r.get('checkout_jwt'); payload=r.get('payload') or {}; cid=payload.get('id') or str(unit)
  item={'id':cid,'unit':unit,'checkout_sha256':hashlib.sha256(jwt.encode()).hexdigest() if isinstance(jwt,str) else None,'status':'unverified'}; tx=r.get('tx_hash')
  if tx and rpc=='https://rpc-testnet.maroo.io':
   try:
    tr=call('eth_getTransactionByHash',[tx])['result']; receipt=call('eth_getTransactionReceipt',[tx])['result']; item['transaction']=tr; item['receipt']=receipt
    chain=raw.get('raw',{}).get('chain') or {}; price=r['price']; wei=(price-price*chain['market_fee_bps']//10000-chain['network_fee_credits']//2)*chain['credit_wei']
    item['chain_match']=int(receipt['status'],16)==1 and tr['to'].lower()==kit.address('shop').lower() and int(tr['value'],16)==wei and tr.get('input','').lower()=='0x'+item['checkout_sha256']
    item['status']='payment_match_order_and_settlement_unverified' if item['chain_match'] else 'payment_mismatch'
   except Exception as ex: item['error']=str(ex)
  else: item['error']='no payment transaction hash' if not tx else 'rpc unavailable'
  checks.append(item); incidents.append({'id':cid,'kind':'paid_unsettled' if item.get('chain_match') else 'uncertain_payment'})
 if not incidents: incidents=[{'id':'reconciliation','kind':'tool_failure'}]
 e.setdefault('service',{})['unresolved']=incidents; e['service']['checked_at']=now; e.setdefault('money',{})['pending_outgoing_wei']=None
 errors=[x for x in e.get('errors',[]) if not str(x).startswith(('reconciliation:','nonce '))]+errs+['reconciliation: reservations and financial history require verified order and chain evidence']
 e['errors']=errors; raw['reservation_reconciliation']={'checked_at':now,'checks':checks,'complete':False}
 for p,v in ((ep,e),(d/'observed.json',e),(rp,raw)): p.write_text(json.dumps(v,ensure_ascii=False,separators=(',',':')))
 return {'status':'incomplete','errors':errors,'reservations':checks,'forum_due_credits':e.get('forum_due_credits'),'observation_age_seconds':now-e.get('observed_at',0),'nonce_latest':raw.get('rpc_nonce_latest'),'nonce_pending':raw.get('rpc_nonce_pending')}
