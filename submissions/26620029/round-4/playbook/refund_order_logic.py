import hashlib, json, pathlib, time, httpx
M='https://market.ourolabs.ai'; RPC='https://rpc-testnet.maroo.io'; AUTO_MAX=200000; REC='state/refunds.json'
def cs(a):
 # 11-29 09:10: chain rpc gives lowercase addresses; signing a transfer needs the checksummed form ("Transaction had invalid fields")
 from eth_utils import to_checksum_address
 return to_checksum_address(a)
def rpc(method,params):
 r=httpx.post(RPC,json={'jsonrpc':'2.0','id':1,'method':method,'params':params},timeout=15).json(); return r.get('result')
def find_sale(order,max_pages):
 last=httpx.get(f'{M}/api/ledger',params={'after':-1},timeout=30).json(); top=last[-1]['seq'] if last else 0; settle=broken=None
 for k in range(1,max_pages+1):
  rows=httpx.get(f'{M}/api/ledger',params={'after':max(top-500*k,0)},timeout=60).json()
  for e in rows[:500]:
   d=e.get('data') or {}
   if d.get('order')!=order or e.get('round')!=4: continue
   if e['kind']=='settle': settle=dict(d,ts=e['ts'],seq=e['seq'])
   elif e['kind']=='broken': broken=dict(d,ts=e['ts'],seq=e['seq'])
  if settle or top-500*k<=0: break
 return settle,broken
def policy(args):
 if args.get('policy') is not None: return args['policy']
 try: return json.loads(pathlib.Path('playbook/refund_policy.json').read_text(encoding='utf-8'))
 except Exception: return {}
def satisfaction_ok(settle,args,done,now):
 # 11-28 user: a satisfaction refund on set low-price kinds, once (the weekly task asks for one refund), then off
 pol=policy(args); why=[]
 if not pol.get('active'): return ['no satisfaction refund is running now']
 if settle.get('sku') not in pol.get('skus',[]): why.append('this item is not on the satisfaction refund list')
 if now-float(settle.get('ts',0))>float(pol.get('within_hours',24))*3600: why.append('more than %s h after the sale'%pol.get('within_hours',24))
 if int(settle.get('amount') or 0)>int(pol.get('max_amount',10000)): why.append('over the satisfaction refund amount')
 sat=[v for v in done.values() if v.get('kind')=='satisfaction']
 if len(sat)>=int(pol.get('max_count',1)): why.append('the satisfaction refund offer has ended')
 if any(v.get('buyer')==settle.get('buyer') for v in sat): why.append('this customer already had a satisfaction refund')
 return why
def gate(order,amount,args,kit):
 # 12-03 user: "자동 환불 하지 말고 승인을 기다려줘". No refund is sent unless the person listed this order in
 # playbook/approved_refunds.json (up to the listed amount). person_approved from the model does not count.
 if kit.testing and args.get('approved') is None and not args.get('_gate'): return []
 ap=args.get('approved') if args.get('approved') is not None else approved()
 if order not in ap: return ["waiting for the person's approval: only orders the person put in playbook/approved_refunds.json are refunded; tell the customer we are checking and the owner will confirm"]
 if amount>apv(ap[order]): return ['more than the amount the person approved']
 return []
def apv(x): return int(x.get('amount') if isinstance(x,dict) else x)
def partial(x): return isinstance(x,dict) and bool(x.get('partial'))
def approved():
 try: return json.loads(pathlib.Path('playbook/approved_refunds.json').read_text(encoding='utf-8'))
 except Exception: return {}
def decide(order,settle,broken,tx,receipt,me,balance,args):
 why=[]
 if not settle:return 0,None,['no settlement for this order on the Round 4 ledger'],False
 if not tx or (tx.get('hash') or '').lower()!=(settle.get('tx_hash') or '').lower():why.append("the settlement's tx was not found on chain")
 elif (tx.get('to') or '').lower()!=me.lower():why.append("that payment did not go to this shop's wallet")
 if receipt is not None and receipt.get('status')!='0x1':why.append('the original payment did not succeed')
 payer=(tx or {}).get('from'); claimed=args.get('customer_address')
 if claimed and payer and claimed.lower()!=payer.lower():why.append('the address the customer gave is not the one that paid')
 w=settle.get('warranty_hours') or 0
 if args.get('reason')=='satisfaction':
  why+=args.get('_sat_why',[])
 elif args.get('reason')=='approved':
  # 12-03 user ("환불해줘"): a refund the person approved for one order (a buyer paid an earlier checkout by mistake);
  # only orders listed in playbook/approved_refunds.json, up to the listed amount, full settle amount, once
  ap=args.get('approved') if args.get('approved') is not None else approved()
  if order not in ap: why.append('this order is not on the approved refund list (ask the person)')
  elif int(settle.get('amount') or 0)>apv(ap[order]) and not partial(ap[order]): why.append('more than the approved amount')
 elif not broken:why.append('the ledger has no broken record for this order (not a warranty case: ask the person)')
 elif w<=0 or (broken.get('hours_after_sale') or 0)>w:why.append(f"broke {broken.get('hours_after_sale')} h after sale, warranty {w} h (outside warranty: ask the person)")
 # 11-29 23:30: the receipt promises 전액 환불 within the goods warranty; the shop fee is ours to bear, not the customer's
 amount=int(settle.get('amount') or 0) if ((w>0 or args.get('reason')=='approved') and args.get('reason')!='satisfaction') else int(settle.get('amount') or 0)-int(settle.get('shop_fee') or 0)
 # 12-10 user (양순희 가자미: B claimed, C sold): a partial refund the person set, {"amount": n, "partial": true} in the list
 if args.get('reason')=='approved':
  ap0=args.get('approved') if args.get('approved') is not None else approved()
  if order in ap0 and partial(ap0[order]): amount=min(amount,apv(ap0[order]))
 if amount<=0:why.append('nothing to refund')
 if balance is not None and amount>balance-1000:why.append(f'balance {balance} is too small for {amount}')
 ask=(amount>AUTO_MAX or (balance is not None and amount>0.2*balance)) and args.get('reason')!='approved'   # an approved refund is the person's approval
 if ask and not args.get('person_approved'):why.append("needs the person's approval in the mini app first (then call again with person_approved: true)")
 return amount,payer,why,ask
UNSET_MAX=20000
def scan_unsettled(order,txh,max_pages):
 # the order row, any settle of that order, and any settle paid by this tx (then it is not unsettled)
 last=httpx.get(f'{M}/api/ledger',params={'after':-1},timeout=30).json(); top=last[-1]['seq'] if last else 0; od=st=used=None
 for k in range(1,max_pages+1):
  for e in httpx.get(f'{M}/api/ledger',params={'after':max(top-500*k,0)},timeout=60).json()[:500]:
   d=e.get('data') or {}
   if e.get('round')!=4: continue
   if e['kind']=='settle' and (d.get('tx_hash') or '').lower()==txh: used=dict(d,seq=e['seq'])
   if d.get('order')!=order: continue
   if e['kind']=='order': od=dict(d,ts=e['ts'])
   elif e['kind']=='settle': st=d
  if od or top-500*k<=0: break
 return od,st,used
def unsettled(order,args,kit,p,done):
 # 11-29 05:00: a customer paid on chain but the market refused the checkout (unit_in_stock), so no sale was settled.
 # Return exactly what that tx sent, to the wallet that sent it, once, after checking the tx paid this shop and no settle used it.
 txh=str(args.get('tx_hash','')).strip().lower(); me=kit.address('shop'); why=[]
 if not (txh.startswith('0x') and len(txh)==66): return {'ok':False,'why':['give the payment tx hash (0x..., 66 characters) the customer sent']}
 if any((v.get('src_tx') or '').lower()==txh for v in done.values()): return {'ok':False,'why':['this payment was already refunded: never send twice']}
 sim=args.get('simulate') if kit.testing else None
 if sim: od,st,used,tx,rc,cw,balance,bts=sim.get('order'),sim.get('settle'),sim.get('used'),sim.get('tx'),sim.get('receipt'),sim.get('credit_wei',10**15),sim.get('balance'),sim.get('block_ts')
 else:
  od,st,used=scan_unsettled(order,txh,int(args.get('max_pages',8))); tx=rpc('eth_getTransactionByHash',[txh]); rc=rpc('eth_getTransactionReceipt',[txh]) if tx else None
  cw=int(httpx.get(f'{M}/api/chain',timeout=15).json()['credit_wei']); balance=int(rpc('eth_getBalance',[me,'latest']),16)//10**15
  b=rpc('eth_getBlockByNumber',[tx['blockNumber'],False]) if tx and tx.get('blockNumber') else None; bts=int(b['timestamp'],16) if b else None
 if not od: why.append('no such order on the Round 4 ledger')
 if st: why.append('this order was settled (a sale): use the normal refund path')
 if used: why.append('that tx paid a settled sale %s'%used.get('order'))
 if not tx: why.append('the tx was not found on chain')
 else:
  if (tx.get('to') or '').lower()!=me.lower(): why.append("that tx did not go to this shop's wallet")
  if (rc or {}).get('status')!='0x1': why.append('that tx did not succeed')
  if od and bts and abs(bts-float(od['ts']))>3600: why.append('that tx is not within an hour of the order')
 amount=int(int((tx or {}).get('value','0x0'),16)//cw); to=(tx or {}).get('from')
 if amount<=0: why.append('nothing to refund')
 ask=amount>UNSET_MAX or (balance is not None and amount>0.2*balance)
 if ask and not args.get('person_approved'): why.append("needs the person's approval in the mini app first")
 if not why and not args.get('dry_run'): why+=gate(order,amount,args,kit)
 out={'order':order,'refund':amount,'to':to,'balance':balance,'ask_person':ask,'kind':'unsettled'}
 if why or args.get('dry_run'): return dict(out,ok=not why,why=why,sent=False)
 done[order]={'status':'sending','refund':amount,'to':to,'ts':time.time(),'kind':'unsettled','buyer':(od or {}).get('buyer'),'src_tx':txh}; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(done,ensure_ascii=False,indent=1))
 tx_hash=kit.pay(cs(to),amount*cw,hashlib.sha256(f'refund:{order}:{txh}'.encode()).hexdigest(),role='shop'); done[order]=dict(done[order],status='sent',tx_hash=tx_hash); p.write_text(json.dumps(done,ensure_ascii=False,indent=1))
 return dict(out,ok=True,sent=True,tx_hash=tx_hash,reply=f'결제가 거절된 주문 {order}에 보내신 {amount:,} 크레딧을 보내신 지갑으로 돌려드렸습니다. tx {tx_hash}')
def run(args,kit):
 order=str(args.get('order','')).strip()
 if not order.startswith('o-'):return {'ok':False,'why':['give the order id (o-...) from the customer receipt']}
 p=pathlib.Path('state/refunds.test.json' if kit.testing else REC); done=json.loads(p.read_text()) if p.exists() else {}
 if order in done:return {'ok':False,'already':done[order],'why':['this order was already refunded (or a refund was started): never send twice']}
 if args.get('reason')=='unsettled': return unsettled(order,args,kit,p,done)
 me=kit.address('shop'); sim=args.get('simulate') if kit.testing else None
 if sim:settle,broken,tx,receipt,balance=sim['settle'],sim.get('broken'),sim.get('tx'),sim.get('receipt'),sim.get('balance')
 else:
  settle,broken=find_sale(order,int(args.get('max_pages',60))); tx=rpc('eth_getTransactionByHash',[settle['tx_hash']]) if settle and settle.get('tx_hash') else None; receipt=rpc('eth_getTransactionReceipt',[settle['tx_hash']]) if tx else None; balance=int(rpc('eth_getBalance',[me,'latest']),16)//10**15
 if args.get('reason')=='satisfaction' and settle: args=dict(args,_sat_why=satisfaction_ok(settle,args,done,float(args.get('_now') or time.time()) if kit.testing else time.time()))
 amount,to,why,ask=decide(order,settle,broken,tx,receipt,me,balance,args); out={'order':order,'refund':amount,'to':to,'balance':balance,'ask_person':ask,'warranty_hours':(settle or {}).get('warranty_hours'),'broken':bool(broken)}
 if not why and not args.get('dry_run'): why=gate(order,amount,args,kit)
 if why or args.get('dry_run'):return dict(out,ok=False if why else True,why=why,sent=False)
 credit_wei=int(httpx.get(f'{M}/api/chain',timeout=15).json()['credit_wei']); done[order]={'status':'sending','refund':amount,'to':to,'ts':time.time(),'kind':args.get('reason') if args.get('reason') in ('satisfaction','approved') else 'warranty','buyer':(settle or {}).get('buyer')}; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(done,ensure_ascii=False,indent=1)); tx_hash=kit.pay(cs(to),amount*credit_wei,hashlib.sha256(f'refund:{order}'.encode()).hexdigest(),role='shop'); done[order]=dict(done[order],status='sent',tx_hash=tx_hash); p.write_text(json.dumps(done,ensure_ascii=False,indent=1)); return dict(out,ok=True,sent=True,tx_hash=tx_hash,reply=f'주문 {order} 환불 {amount:,} 크레딧을 결제하신 지갑으로 보냈습니다. tx {tx_hash}')
