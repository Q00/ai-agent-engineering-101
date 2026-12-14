import os,json,time,fcntl,httpx

def own_sealed(e,urls):
 return e.get('kind')=='settle' and bool(e.get('data',{}).get('sealed')) and str(e.get('data',{}).get('shop','')).rstrip('/') in {str(u).rstrip('/') for u in urls}

def check(tx,receipt,shop,market,credit,entries,book,source,retry=False):
 try:
  if not isinstance(tx,dict) or not isinstance(receipt,dict): return {'decision':'reject','why':'거래 또는 영수증 없음'}
  if str(tx.get('hash','')).lower()!=source.lower(): return {'decision':'reject','why':'거래 해시 불일치'}
  if str(tx.get('to','')).lower()!=shop.lower() or int(receipt.get('status','0x0'),16)!=1: return {'decision':'reject','why':'수신처 또는 영수증 불일치'}
  value=int(tx.get('value','0x0'),16); credit=int(credit)
  if credit<=0 or value<=0 or value%credit: return {'decision':'reject','why':'금액 단위 오류'}
  amount=value//credit; dest=tx.get('from','')
  if not isinstance(dest,str) or len(dest)!=42 or not dest.startswith('0x') or any(c not in '0123456789abcdefABCDEF' for c in dest[2:]) or dest.lower() in (shop.lower(),market.lower()): return {'decision':'reject','why':'환불 주소 오류'}
  if amount>30000: return {'decision':'reject','why':'한도 초과','amount':amount}
  for e in entries:
   d=e.get('data',{})
   if e.get('kind')=='settle' and str(d.get('tx_hash','')).lower()==source.lower(): return {'decision':'reject','why':'이미 정산됨','amount':amount}
  pending=False
  for b in book:
   if str(b.get('source_tx','')).lower()!=source.lower(): continue
   if b.get('type')=='refund': return {'decision':'reject','why':'이미 환불됨','amount':amount}
   if b.get('type')=='refund_pending': pending=True
   if b.get('type')=='refund_failed': pending=False
  if pending and not retry: return {'decision':'reject','why':'환불 진행 중','amount':amount}
  return {'decision':'eligible','why':'체인·원장·장부 검사 통과; 상품 미수령과 고객 확인은 별도','amount':amount,'to':dest}
 except (ValueError,TypeError,AttributeError): return {'decision':'reject','why':'검사 자료 오류'}

def ledger_start(first_ts,ts0,lo,hi):
 """12-06: the scan from seq 3,500 passed 180 pages (~95,000 entries) and every refund timed out at 90 s. A settle of a
 transfer can only come after it, so start at the last page whose first entry is over 10 minutes older than the transfer."""
 while hi-lo>500:
  mid=(lo+hi)//2
  t=first_ts(mid)
  if t is not None and t<ts0-600: lo=mid
  else: hi=mid
 return lo

assert ledger_start(lambda a:a*10.0,50000.0,3500,9000)==4875
assert ledger_start(lambda a:a*10.0,1.0,3500,9000)==3500

def index_entries(path,source):
 """12-12 (diagnosis approval (B)): 5 refunds timed out scanning the ledger from 12-07 to now. hq/refund_index.py scans the whole
 ledger once and writes every open settle's tx_hash up to head_seq (it refuses to write if one of ours is sealed). Returns
 (head_seq, the settles of this source in it); None for no file or any doubt, and the caller scans the full ledger as before."""
 try:
  with open(path,encoding='utf-8') as f: ix=json.load(f)
  head=ix['head_seq']; hs=ix['hashes']
  if ix.get('v')!=1 or not isinstance(head,int) or head<=0 or not isinstance(hs,list) or ix.get('own_sealed')!=0 or ix.get('from_seq')!=0: return None
  if any(not isinstance(h,str) or len(h)!=66 or not h.startswith('0x') for h in hs): return None
  return head,[{'kind':'settle','data':{'tx_hash':h}} for h in hs if h.lower()==source.lower()]
 except Exception: return None

def run(args,kit):
 source=args.get('tx_hash',''); customer=args.get('customer',''); approved=args.get('approved') is True
 if not isinstance(source,str) or len(source)!=66 or not source.startswith('0x') or any(c not in '0123456789abcdefABCDEF' for c in source[2:]) or not isinstance(customer,str) or not customer.strip(): return {'ok':False,'why':'해시 또는 고객 오류'}
 base=kit.market.rstrip('/'); headers={'authorization':'Bearer '+kit.token('shop')}
 def rpc(method,params=None):
  r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':method,'params':params or [source]},timeout=12); r.raise_for_status(); j=r.json()
  if j.get('error'): raise ValueError('RPC error')
  return j.get('result')
 try:
  with open('data/settle_state.json',encoding='utf-8') as f: urls=json.load(f)['urls']
  if not isinstance(urls,list) or not urls or not all(isinstance(u,str) and u.rstrip('/') for u in urls): raise ValueError('shop urls unavailable')
  tx=rpc('eth_getTransactionByHash'); receipt=rpc('eth_getTransactionReceipt')
  r=httpx.get(base+'/api/chain',timeout=12); r.raise_for_status(); chain=r.json(); credit=chain['credit_wei']; market=chain['market_address']; entries=[]; after=3500
  try:
   ts0=int(rpc('eth_getBlockByNumber',[tx['blockNumber'],False])['timestamp'],16)
   hi=int(json.load(open('data/settle_state.json',encoding='utf-8')).get('after') or 0)
   def first_ts(a):
    b=httpx.get(base+'/api/ledger',params={'after':a},timeout=12).json()
    return float(b[0]['ts']) if isinstance(b,list) and b else None
   if hi>after: after=ledger_start(first_ts,ts0,after,hi)
  except Exception: after=3500   # shortcut: falls back to the full scan, which can time out; then report, never retry blindly
  ix=index_entries('data/refund_index.json',source)   # 12-12: settles up to the index head (hq/refund_index.py, one scan); live scan only after it
  if ix: after,pre=ix; entries+=pre
  for page in range(400):   # 20 pages ended at seq 13,500; on 11-27 the ledger passed 18,500 and every refund stopped
   r=httpx.get(base+'/api/ledger',params={'after':after},timeout=12); r.raise_for_status(); batch=r.json()
   if not isinstance(batch,list): raise ValueError('ledger format')
   for e in batch:
    if e.get('kind')=='settle' and e.get('data',{}).get('sealed'):
     if not own_sealed(e,urls): continue
     order=e['data'].get('order')
     if not order: raise ValueError('sealed order missing')
     s=httpx.get(base+'/api/ledger/sealed',params={'order':order},headers=headers,timeout=12)
     if s.status_code!=200: raise ValueError('sealed settlement cannot be checked')
     sj=s.json(); detail=sj.get('data') if isinstance(sj,dict) else None
     if not isinstance(detail,dict) or 'tx_hash' not in detail: raise ValueError('sealed settlement details unavailable')
     entries.append({'kind':'settle','data':detail})
    else: entries.append(e)
   if len(batch)<500: break
   nxt=max(int(e['seq']) for e in batch)
   if nxt<=after: raise ValueError('ledger pagination')
   after=nxt
  else: raise ValueError('ledger scan incomplete')
  os.makedirs('data',exist_ok=True)
  with open('data/book.jsonl','a+',encoding='utf-8') as f:
   fcntl.flock(f,fcntl.LOCK_EX); f.seek(0); book=[]
   for line in f:
    if line.strip(): book.append(json.loads(line))
   result=check(tx,receipt,kit.address('shop'),market,credit,entries,book,source,approved and args.get('retry') is True); result.update({'customer':customer,'source_tx':source,'dry':not approved})
   if not approved or result['decision']!='eligible': return {'ok':True,**result}
   from eth_utils import to_checksum_address
   dest=to_checksum_address(result['to']); result['to']=dest
   pending={'type':'refund_pending','order':'unsettled','source_tx':source,'buyer':customer,'amount':result['amount'],'to':dest,'ts':int(time.time())}
   f.seek(0,2); f.write(json.dumps(pending,ensure_ascii=False)+'\n'); f.flush(); os.fsync(f.fileno())
   try: sent=kit.pay(dest,result['amount']*int(credit),'',role='shop')
   except Exception as e:
    f.write(json.dumps({'type':'refund_failed','source_tx':source,'why':str(e)[:250],'ts':int(time.time())},ensure_ascii=False)+'\n'); f.flush(); os.fsync(f.fileno())
    return {'ok':False,'decision':'failed','why':str(e)[:250],'source_tx':source}
   f.write(json.dumps({'type':'refund','order':'unsettled','source_tx':source,'buyer':customer,'amount':result['amount'],'to':dest,'tx_hash':sent,'ts':int(time.time())},ensure_ascii=False)+'\n'); f.flush(); os.fsync(f.fileno())
   try:   # the note the answering tool reads (carenotes.refund_answer) when this customer asks whether the refund arrived
    try: care=json.load(open('data/care.json',encoding='utf-8'))
    except Exception: care={}
    care[customer]=care.get(customer,[])+[{'ts':int(time.time()),'kind':'refunded','amount':result['amount'],'tx_hash':sent}]
    json.dump(care,open('data/care.json','w',encoding='utf-8'),ensure_ascii=False)
   except Exception: pass
   return {'ok':True,**result,'refund_tx':sent}
 except Exception as e: return {'ok':False,'decision':'undetermined','why':str(e)[:250],'dry':not approved}
