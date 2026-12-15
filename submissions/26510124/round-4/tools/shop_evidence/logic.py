import json,time,httpx
from pathlib import Path

def run(args,kit):
 d=Path('state/shop');d.mkdir(parents=True,exist_ok=True);now=int(time.time());raw={};errors=[];received=None;headers={'Authorization':'Bearer '+kit.token('shop'),'Cache-Control':'no-cache, no-store'}
 def get(path,auth=False,params=None):
  r=httpx.get(kit.market+path,headers=headers if auth else {'Cache-Control':'no-cache, no-store'},params=params,timeout=15);r.raise_for_status();return r.json()
 for name,path,auth in [('chain','/api/chain',False),('inventory','/api/inventory',True),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False)]:
  # inventory is deferred until after slow ledger/RPC work so grades are fresh
  if name=='inventory':raw[name]=None;continue
  try:
   raw[name]=get(path,auth,{'_fresh':time.time_ns()})
   if name=='restock':received=time.time()
  except Exception as ex:raw[name]=None;errors.append(name+': '+str(ex))
 chain=raw.get('chain') or {};rpc=chain.get('rpc');addr=kit.address('shop');replies={}
 def call(method,params):
  if rpc!='https://rpc-testnet.maroo.io':raise ValueError('invalid rpc')
  r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':method,'params':params},timeout=15);r.raise_for_status();v=r.json()
  if not isinstance(v,dict) or v.get('result') is None:raise ValueError('missing rpc result')
  return v
 for name,method,params in [('balance','eth_getBalance',[addr,'latest']),('gas','eth_gasPrice',[]),('nonce_latest','eth_getTransactionCount',[addr,'latest']),('nonce_pending','eth_getTransactionCount',[addr,'pending'])]:
  try:replies[name]=call(method,params)
  except Exception as ex:replies[name]=None;errors.append('rpc '+name+': '+str(ex))
 def num(name):
  try:return int(replies[name]['result'],16)
  except Exception:return None
 ledger=[];after=0;complete=False;tip=None
 try:
  # Resume from the saved rows only while their tail is one unbroken hash chain. The market must then
  # return that same last row again (same seq and hash); if it does not, the whole ledger is read again.
  # The harness archives old rows, so the tail may start after seq 1; rows kept before it (this shop's own
  # older rows) are carried unchanged and must be older than the tail.
  try:
   saved=json.loads((d/'evidence_raw.json').read_text())['raw']['ledger'];k=len(saved)-1
   while k>0 and saved[k]['seq']==saved[k-1]['seq']+1 and saved[k]['prev']==saved[k-1]['hash']:k-=1
   for x in saved[k:]:
    if type(x['seq'])!=int or x['seq']<1 or type(x['hash'])!=str or not x['hash']:raise ValueError('ledger chain')
   older=[x['seq'] for x in saved[:k]]
   if any(type(x)!=int or x<1 for x in older) or older!=sorted(set(older)) or (older and older[-1]>=saved[k]['seq']):raise ValueError('ledger chain')
   if saved:ledger=saved[:-1];after=saved[-1]['seq']-1;tip=saved[-1]
  except Exception:ledger=[];after=0;tip=None
  stop=time.monotonic()+100
  for i in range(4000):
   if time.monotonic()>stop:raise ValueError('ledger time budget; the saved pages resume on the next run')
   rows=get('/api/ledger',params={'after':after})
   if not isinstance(rows,list):raise ValueError('ledger shape')
   if tip is not None:
    if not rows or not isinstance(rows[0],dict) or rows[0].get('seq')!=tip['seq'] or rows[0].get('hash')!=tip['hash']:ledger=[];after=0;tip=None;continue
    tip=None
   if not rows:complete=True;break
   seq=[x.get('seq') for x in rows if isinstance(x,dict)]
   if len(seq)!=len(rows) or any(type(x)!=int for x in seq) or min(seq)<=after or seq!=sorted(set(seq)):raise ValueError('ledger pagination')
   ledger.extend(rows);after=seq[-1]
  if not complete:raise ValueError('ledger page limit')
 except Exception as ex:errors.append('ledger: '+str(ex))
 raw['ledger']=ledger;files={}
 for fn in ['purchases.json','intents.json','refunds.json','payments.json','settlements.json','reservations.json','checkout_events.json','forum_votes.json']:
  p=d/fn
  try:files[fn]=json.loads(p.read_text()) if p.exists() else None
  except Exception as ex:files[fn]=None;errors.append('local '+fn+': '+str(ex))
 purchases=files['purchases.json'];receipts={};acquired=None;spent=None;pending=None;incidents=[]
 try:
  if not isinstance(purchases,dict):raise ValueError('purchase history unavailable')
  seen=set();nonces=set();n=cost=0
  for rec in purchases.values():
   if not isinstance(rec,dict) or rec.get('status')!='confirmed':raise ValueError('unresolved purchase')
   tx=rec['tx_hash'];q=rec['quote'];qr=rec['quote_response'];result=rec['result']
   if q in seen or tx in seen:raise ValueError('duplicate purchase')
   seen.update((q,tx));rc=call('eth_getTransactionReceipt',[tx]);tr=call('eth_getTransactionByHash',[tx]);receipts[tx]={'receipt':rc,'transaction':tr};t=tr['result'];r=rc['result'];pay=qr['pay']
   if int(r['status'],16)!=1 or t['from'].lower()!=addr.lower() or t['to'].lower()!=pay['to'].lower() or int(t['value'],16)!=int(pay['wei']) or t.get('input','').lower()!=pay['data'].lower() or result['total']!=qr['total'] or len(result['units'])!=rec['qty']:raise ValueError('purchase receipt mismatch')
   nonces.add(int(t['nonce'],16));n+=rec['qty'];cost+=qr['total']
  if not complete:raise ValueError('incomplete ledger')
  supplies=[x for x in ledger if x.get('round')==4 and x.get('kind')=='supply' and isinstance(x.get('data'),dict) and x['data'].get('shop')==kit.name]
  if len(supplies)!=len(purchases) or {x['data'].get('tx_hash') for x in supplies}!={r['tx_hash'] for r in purchases.values()}:raise ValueError('supply ledger mismatch')
  acquired=n;spent=cost
  nl=num('nonce_latest');np=num('nonce_pending')
  if nl is None or np is None or nl!=np or nonces!=set(range(nl)):raise ValueError('wallet nonce history incomplete')
  for fn in ['intents.json','refunds.json','payments.json','settlements.json','reservations.json','checkout_events.json']:
   if files[fn] not in (None,{},[]):raise ValueError('financial history requires order reconciliation: '+fn)
  pending=0
 except Exception as ex:errors.append('reconciliation: '+str(ex));incidents.append({'id':'reconciliation','kind':'tool_failure'})
 forum_due=None
 votes=files['forum_votes.json']
 if votes not in (None,{},[]):incidents.append({'id':'forum_votes','kind':'tool_failure'})
 # final inventory GET: grade timestamp is the real time immediately before this request
 inv={};grade_at=None
 try:
  t0=int(time.time())
  v=get('/api/inventory',True,{'_fresh':time.time_ns()})
  raw['inventory']=v
  if not isinstance(v,dict):raise ValueError('inventory shape')
  inv=v;grade_at=t0
 except Exception as ex:errors.append('inventory: '+str(ex))
 cat=raw.get('catalog');arr=cat if isinstance(cat,list) else cat.get('items') if isinstance(cat,dict) else None
 if not isinstance(arr,list):errors.append('catalog shape');arr=[]
 owned=inv.get('units');units=[]
 if not isinstance(owned,list):errors.append('inventory units');owned=[]
 for u in owned:
  if isinstance(u,dict) and u.get('unit'):
   cert=u.get('cert') or {};cert=cert.get('cert',cert) if isinstance(cert,dict) else {}
   units.append({'id':u['unit'],'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':grade_at,'cost':u.get('cost'),'storage_cost':u.get('storage_cost'),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':u.get('expires_at')})
 skus={u['sku'] for u in units};catalog={x['sku']:{'kind':x.get('kind'),'name':x.get('name'),'list_price':x.get('list_price')} for x in arr if isinstance(x,dict) and x.get('sku') in skus}
 win=raw.get('restock') or {};network=chain.get('network_fee_credits');gas=num('gas');next_supply=None
 if isinstance(win,dict) and type(win.get('now')) in (int,float) and type(win.get('opens_at')) in (int,float) and received is not None:next_supply=int(received+win['opens_at']-win['now'])
 else:errors.append('restock timing unavailable')
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':chain.get('credit_wei'),'balance_wei':num('balance'),'gas_reserve_wei':gas*300000 if gas is not None else None,'pending_outgoing_wei':pending},'gas_calculation':{'gas_price_wei':gas,'gas_limit_bound':300000},'fees':{'seller_bps':chain.get('market_fee_bps'),'seller_fixed':network//2 if type(network)==int else None,'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':inv.get('storage_due_with_next_lot'),'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':round(inv['storage_per_day']*10000) if isinstance(inv.get('storage_per_day'),(int,float)) else None,'goods_hold_seconds':int(inv['goods_lose_a_grade_every_hours']*3600) if isinstance(inv.get('goods_lose_a_grade_every_hours'),(int,float)) else None},'next_supply_at':next_supply,'catalog':catalog,'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':now,'unresolved':incidents},'launch':{'capital_credits':inv.get('start'),'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{},'errors':errors}
 data={'observed_at':now,'restock_received_at':received,'inventory_observed_at':grade_at,'raw':raw,'rpc_balance':replies.get('balance'),'rpc_wallet':addr,'rpc_nonce_latest':replies.get('nonce_latest'),'rpc_nonce_pending':replies.get('nonce_pending'),'rpc_receipts':receipts,'reconciliation':{'files':files,'ledger_complete':complete,'complete':not incidents and not errors}}
 for path,value in [('evidence_raw.json',data),('evidence.json',e),('observed.json',e)]:(d/path).write_text(json.dumps(value,ensure_ascii=False,separators=(',',':')))
 return {'status':'complete' if data['reconciliation']['complete'] else 'incomplete','errors':errors,'ledger_rows':len(ledger),'ledger_complete':complete,'acquired_units':acquired,'spent_credits':spent,'units':len(units),'inventory_observed_at':grade_at,'next_supply_at':next_supply,'forum_due_credits':forum_due}
