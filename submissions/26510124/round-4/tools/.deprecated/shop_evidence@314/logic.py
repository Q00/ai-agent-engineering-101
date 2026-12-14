import json,time,hashlib
from pathlib import Path
import httpx

def run(args,kit):
 d=Path('state/shop'); now=int(time.time()); ep=d/'evidence.json'; rp=d/'evidence_raw.json'
 try:
  e=json.loads(ep.read_text()); raw=json.loads(rp.read_text()); reservations=json.loads((d/'reservations.json').read_text())
  if not isinstance(e,dict) or not isinstance(raw,dict) or not isinstance(reservations,dict): raise ValueError('invalid stored observation or reservations')
 except Exception as ex: return {'status':'incomplete','errors':['local evidence: '+str(ex)]}
 rpc=(raw.get('raw',{}).get('chain') or {}).get('rpc'); checks=[]; incidents=[]
 for unit,r in reservations.items():
  if not isinstance(r,dict): incidents.append({'id':str(unit),'kind':'tool_failure'}); continue
  if r.get('state') not in ('reserved','uncertain','paid'): continue
  jwt=r.get('checkout_jwt'); payload=r.get('payload') or {}; cid=payload.get('id') or str(unit)
  item={'id':cid,'unit':unit,'checkout_sha256':hashlib.sha256(jwt.encode()).hexdigest() if isinstance(jwt,str) else None,'status':'unverified'}
  tx=r.get('tx_hash')
  if tx and rpc=='https://rpc-testnet.maroo.io':
   try:
    def call(method):
     response=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':method,'params':[tx]},timeout=15);response.raise_for_status();obj=response.json()
     if obj.get('result') is None: raise ValueError('missing RPC result')
     return obj['result']
    tr=call('eth_getTransactionByHash'); receipt=call('eth_getTransactionReceipt'); item['transaction']=tr;item['receipt']=receipt
    chain=raw.get('raw',{}).get('chain') or {}; price=r['price']; wei=(price-price*chain['market_fee_bps']//10000-chain['network_fee_credits']//2)*chain['credit_wei']
    item['chain_match']=int(receipt['status'],16)==1 and tr['to'].lower()==kit.address('shop').lower() and int(tr['value'],16)==wei and tr.get('input','').lower()=='0x'+item['checkout_sha256']
    item['status']='payment_match_order_and_settlement_unverified' if item['chain_match'] else 'payment_mismatch'
   except Exception as ex:item['error']=str(ex)
  else:item['error']='no payment transaction hash' if not tx else 'rpc unavailable'
  checks.append(item);incidents.append({'id':cid,'kind':'paid_unsettled' if item.get('chain_match') else 'uncertain_payment'})
 if not incidents: incidents=[{'id':'reconciliation','kind':'tool_failure'}]
 e.setdefault('service',{})['unresolved']=incidents
 e['service']['checked_at']=now
 e.setdefault('money',{})['pending_outgoing_wei']=None
 errors=[x for x in e.get('errors',[]) if not str(x).startswith('reconciliation:')]
 errors.append('reconciliation: reservations and financial history require verified order and chain evidence')
 e['errors']=errors
 raw['reservation_reconciliation']={'checked_at':now,'checks':checks,'complete':False}
 for p,v in [(ep,e),(d/'observed.json',e),(rp,raw)]:p.write_text(json.dumps(v,ensure_ascii=False,separators=(',',':')))
 return {'status':'incomplete','errors':errors,'reservations':checks,'forum_due_credits':e.get('forum_due_credits'),'observation_age_seconds':now-e.get('observed_at',0)}
