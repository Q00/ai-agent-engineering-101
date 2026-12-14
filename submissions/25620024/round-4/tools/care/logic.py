import json, os, time, datetime, fcntl, re, httpx
AUTO_MAX=30000
DAILY=100000

def read_book():
 out=[]
 try:
  with open('data/book.jsonl',encoding='utf-8') as f:
   for l in f:
    try: out.append(json.loads(l))
    except (ValueError,TypeError): pass
 except FileNotFoundError: pass
 return out

def append(rec):
 os.makedirs('data',exist_ok=True)
 with open('data/book.jsonl','a',encoding='utf-8') as f:
  f.write(json.dumps(rec,ensure_ascii=False)+'\n'); f.flush(); os.fsync(f.fileno())

def find_sale(entries,urls,identifier):
 urls={str(x).rstrip('/') for x in urls if x}
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('kind')!='settle': continue
  d=e.get('data') or {}
  if str(d.get('shop','')).rstrip('/') not in urls: continue
  if not any(d.get(k) is not None and str(d[k])==str(identifier) for k in ('order','tx_hash','unit')): continue
  sale={k:d.get(k) for k in ('order','buyer','amount','item','name','grade','tx_hash','warranty_hours')}
  sale['ts']=e.get('ts',d.get('ts'))
  return sale
 return None

def judge(sale,book,customer,now):
 if not sale: return 'reject',0,'우리 판매를 찾지 못했습니다'
 if customer and str(sale.get('buyer'))!=str(customer): return 'reject',0,'구매자 불일치'
 order=sale.get('order')
 if any(z.get('type') in ('refund','refund_pending') and str(z.get('order'))==str(order) for z in book): return 'reject',0,'이미 환불했거나 송금 결과 확인이 필요합니다'
 try:
  amt=int(sale['amount'])
  if amt<=0 or isinstance(sale['amount'],bool) or str(amt)!=str(sale['amount']): raise ValueError()
 except (ValueError,TypeError,KeyError): return 'reject',0,'판매 금액 확인 불가'
 today=datetime.datetime.fromtimestamp(now,datetime.timezone.utc).date()
 total=0
 for z in book:
  if z.get('type')!='refund': continue
  try:
   if datetime.datetime.fromtimestamp(float(z['ts']),datetime.timezone.utc).date()==today: total+=int(z['amount'])
  except (ValueError,TypeError,KeyError,OverflowError): return 'reject',0,'환불 장부 확인 불가'
 if amt>AUTO_MAX or total+amt>DAILY: return 'needs_hq',amt,'환불 한도 초과: 사장님 승인 필요'
 return 'auto',amt,'원장 확인, 한도 이내'

def verify(args,kit):
 ident=next((args.get(k) for k in ('order','tx_hash','unit') if args.get(k)),None)
 if not ident: return {'ok':False,'error':'identifier_required'}
 try:
  with open('data/settle_state.json',encoding='utf-8') as f: urls=json.load(f)['urls']
  if not isinstance(urls,list) or not urls: raise ValueError('empty urls')
 except (OSError,ValueError,KeyError,TypeError): return {'ok':False,'error':'shop_urls_unavailable'}
 after=3500; sale=None
 for page in range(400):   # 20 pages ended at seq 13,500 (11-28: verify answered ledger_page_limit)
  r=httpx.get(kit.market.rstrip('/')+'/api/ledger',params={'after':after},timeout=10); r.raise_for_status(); entries=r.json()
  if not isinstance(entries,list): return {'ok':False,'error':'invalid_ledger_response'}
  sale=find_sale(entries,urls,ident)
  if sale: break
  if len(entries)<500: break
  seqs=[int(e['seq']) for e in entries if isinstance(e,dict) and e.get('seq') is not None]
  if not seqs or max(seqs)<=after: return {'ok':False,'error':'ledger_pagination_failed'}
  after=max(seqs)
 else: return {'ok':False,'error':'ledger_page_limit'}
 now=int(time.time()); decision,amount,why=judge(sale,read_book(),args.get('customer'),now)
 append({'type':'refund_check','order':sale.get('order') if sale else args.get('order'),'decision':decision,'amount':amount,'why':why,'sale':sale,'ts':now})
 return {'ok':True,'decision':decision,'amount':amount,'why':why,'sale':sale}

def run(args,kit):
 op=str(args.get('op','')); now=int(time.time())
 if op=='verify': return verify(args,kit)
 if op=='remember':
  c=str(args.get('customer','')).strip(); note=str(args.get('note','')).strip()
  if not c or not note: return {'ok':False,'error':'customer_and_note_required'}
  append({'type':'customer','customer':c,'note':note,'ts':now}); return {'ok':True}
 if op=='recall':
  c=str(args.get('customer','')).strip(); book=read_book()
  return {'ok':True,'notes':[z['note'] for z in book if z.get('type')=='customer' and z.get('customer')==c][-10:],'purchases':sum(1 for z in book if z.get('type')=='purchase' and z.get('customer')==c)}
 if op=='refund':
  if not args.get('order') or not args.get('customer'): return {'ok':False,'error':'order_and_customer_required'}
  os.makedirs('data',exist_ok=True)
  with open('data/book.jsonl','a+',encoding='utf-8') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX)
   result=verify(args,kit)
   if not result.get('ok') or result.get('decision')=='reject' or (result.get('decision')=='needs_hq' and args.get('approved') is not True): return result
   sale=result['sale']; amount=result['amount']
   if amount>AUTO_MAX: return {'ok':False,'error':'pay_limit_30000_requires_permission_change'}
   if not sale.get('tx_hash'): return {'ok':False,'error':'sale_tx_hash_missing'}
   rpc=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':'eth_getTransactionByHash','params':[sale['tx_hash']]},timeout=10); rpc.raise_for_status(); to=(rpc.json().get('result') or {}).get('from','')
   chain=httpx.get(kit.market.rstrip('/')+'/api/chain',timeout=10); chain.raise_for_status(); chain=chain.json()
   if not isinstance(to,str) or not re.fullmatch(r'0x[0-9a-fA-F]{40}',to) or to.lower() in (str(chain.get('market_address','')).lower(),kit.address('shop').lower()): return {'ok':False,'error':'invalid_recipient'}
   try: credit_wei=int(chain['credit_wei']); assert credit_wei>0
   except (ValueError,TypeError,KeyError,AssertionError): return {'ok':False,'error':'invalid_credit_wei'}
   append({'type':'refund_pending','order':sale['order'],'buyer':sale['buyer'],'amount':amount,'to':to,'ts':int(time.time())})
   try: tx=kit.pay(to,amount*credit_wei,'',role='shop')
   except Exception: return {'ok':False,'error':'payment_uncertain_manual_review'}
   rec={'type':'refund','order':sale['order'],'buyer':sale['buyer'],'amount':amount,'to':to,'tx_hash':tx,'ts':int(time.time())}; append(rec)
   return {'ok':True,'refund':rec}
 return {'ok':False,'error':'unknown_op'}
