import httpx,json,os,re,fcntl

def uniq(xs):
 out=[]; seen=set()
 for x in xs:
  k=json.dumps(x,sort_keys=True,ensure_ascii=False,default=str)
  if k not in seen: seen.add(k); out.append(x)
 return out

def data(e):
 x=e.get('data',{}) if isinstance(e,dict) else {}
 return x if isinstance(x,dict) else {}

def ledger_rows(c,base):
 rows=[]; after=0
 for _ in range(20):
  r=c.get(base+'/api/ledger',params={'after':after,'limit':500},timeout=10); r.raise_for_status()
  raw=r.json(); page=raw if isinstance(raw,list) else raw.get('entries',raw.get('ledger',[]))
  if not isinstance(page,list) or not page: break
  rows.extend(page)
  seqs=[e.get('seq') for e in page if isinstance(e,dict) and isinstance(e.get('seq'),int)]
  if not seqs or len(page)<500: break
  nxt=max(seqs)
  if nxt<=after: break
  after=nxt
 return rows

def run(args,kit):
 try:
  if not isinstance(args,dict): return {'ok':False,'error':'invalid_args','warranty_ready':False}
  mode=args.get('mode','discover')
  if mode=='discover':
   paths={'clearing':'/entities/clearing/.well-known/agent-card.json','bank':'/entities/bank/.well-known/agent-card.json'}
   ent=args.get('entity')
   if ent is not None and ent not in paths: return {'ok':False,'error':'invalid_entity','warranty_ready':False}
   cards={}
   with httpx.Client(timeout=10,follow_redirects=False) as c:
    for n,p in paths.items():
     if ent and ent!=n: continue
     r=c.get(kit.market.rstrip('/')+p); r.raise_for_status(); v=r.json()
     cards[n]={'name':v.get('name'),'skills':v.get('skills',[])} if args.get('skills_only') else v
   return {'ok':True,'warranty_ready':True,'cards':cards}
  if mode!='refund': return {'ok':False,'error':'unknown_mode','warranty_ready':False}
  order=args.get('order')
  if not isinstance(order,str) or not order.strip(): return {'ok':False,'error':'invalid_order','warranty_ready':True}
  with httpx.Client(timeout=10,follow_redirects=False) as c:
   rows=ledger_rows(c,kit.market.rstrip('/'))
   own=kit.shop_url.rstrip('/')
   ss=uniq([e for e in rows if e.get('kind')=='settle' and data(e).get('order')==order and str(data(e).get('shop','')).rstrip('/')==own])
   bb=uniq([e for e in rows if e.get('kind')=='broken' and data(e).get('order')==order and str(data(e).get('shop','')).rstrip('/')==own])
   if len(ss)!=1 or len(bb)!=1: return {'ok':False,'error':'ledger_not_unique','warranty_ready':True}
   s,b=data(ss[0]),data(bb[0])
   if str(b.get('refunded',0)).lower() not in ('0','false','none','') or b.get('unit')!=s.get('unit') or b.get('buyer')!=s.get('buyer'): return {'ok':False,'error':'not_eligible','warranty_ready':True}
   try: eligible=0<=float(b.get('hours_after_sale'))<float(b.get('warranty_hours')) and float(b.get('warranty_hours'))==float(s.get('warranty_hours'))
   except Exception: eligible=False
   if not eligible: return {'ok':False,'error':'not_eligible','warranty_ready':True}
   price=s.get('amount')
   if isinstance(price,bool) or not isinstance(price,int) or not 0<price<=30000: return {'ok':False,'error':'invalid_amount','warranty_ready':True}
   txh=s.get('tx_hash') or s.get('txHash')
   r=c.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':'eth_getTransactionByHash','params':[txh]}); r.raise_for_status(); tx=r.json().get('result') or {}
   if not tx.get('blockHash') or not tx.get('blockNumber') or tx.get('status','0x1') not in ('0x1',1): return {'ok':False,'error':'payment_not_confirmed','warranty_ready':True}
   buyer=tx.get('from',''); to=tx.get('to','')
   if not re.fullmatch(r'0x[0-9a-fA-F]{40}',buyer) or to.lower()!=kit.address('shop').lower(): return {'ok':False,'error':'invalid_payment_transaction','warranty_ready':True}
   received=price-price//100-210
   try: value=int(tx.get('value','0x0'),16)
   except Exception: value=0
   if value!=received*10**15: return {'ok':False,'error':'payment_amount_mismatch','warranty_ready':True}
  path='tmp/test/pay_log.json' if kit.testing else 'pay_log.json'; os.makedirs(os.path.dirname(path) or '.',exist_ok=True)
  with open(path,'a+',encoding='utf8') as f:
   fcntl.flock(f,fcntl.LOCK_EX); f.seek(0); raw=f.read().strip()
   try: log=json.loads(raw) if raw else []
   except Exception: return {'ok':False,'error':'invalid_pay_log','warranty_ready':True}
   if not isinstance(log,list): return {'ok':False,'error':'invalid_pay_log','warranty_ready':True}
   if any(isinstance(x,dict) and x.get('order')==order and x.get('kind')=='refund' for x in log): return {'ok':False,'error':'already_refunded_or_pending','warranty_ready':True}
   log=[x for x in log if not(isinstance(x,dict) and x.get('order')==order and x.get('kind')=='refund_pending')]
   log.append({'kind':'refund_pending','order':order,'amount':price,'to':buyer}); f.seek(0); f.truncate(); json.dump(log,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno())
   try: txhash=kit.pay(buyer,price*10**15,role='shop')
   except Exception as ex: return {'ok':False,'error':'refund_payment_failed','detail':str(ex),'order':order,'warranty_ready':True}
   log[-1]={'kind':'refund','order':order,'amount':price,'to':buyer,'tx':txhash}; f.seek(0); f.truncate(); json.dump(log,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno())
  return {'ok':True,'order':order,'buyer':s.get('buyer'),'price':price,'received':received,'refund':price,'tx':txhash,'message':f'주문 {order}의 결제 가격은 {price}원, 매장 수령액은 {received}원이며 {price}원을 전액 환불했습니다. 거래 해시: {txhash}. 추가로 드릴 금액은 없습니다.','warranty_ready':True}
 except Exception as ex: return {'ok':False,'error':str(ex),'warranty_ready':False}
