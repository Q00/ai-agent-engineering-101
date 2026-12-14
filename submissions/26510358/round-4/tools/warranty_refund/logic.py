import httpx,json,os,re,fcntl,time
try:
 from eth_utils import to_checksum_address
except Exception:
 to_checksum_address=None

def uniq(xs):
 out=[];seen=set()
 for x in xs:
  z=json.dumps(x,sort_keys=True,ensure_ascii=False,default=str)
  if z not in seen:seen.add(z);out.append(x)
 return out

def d(e):
 x=e.get('data',{}) if isinstance(e,dict) else {}
 return x if isinstance(x,dict) else {}

def json_body(r,label):
 try:
  text=r.text
  if not text or not text.strip(): return None,label+'_empty_response'
  return json.loads(text),None
 except Exception:return None,label+'_invalid_json'

def checksum(addr):
 if not isinstance(addr,str) or not re.fullmatch(r'0x[0-9a-fA-F]{40}',addr): raise ValueError('invalid_buyer_address')
 if to_checksum_address:return to_checksum_address(addr)
 return addr

def save_log(path,log):
 with open(path,'w',encoding='utf8') as f:
  json.dump(log,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())

def run(a,k):
 try:
  if not isinstance(a,dict):return {'ok':False,'error':'invalid_args','warranty_ready':False}
  mode=a.get('mode','discover');base=k.market.rstrip('/')
  if mode=='discover':
   ps={'clearing':'/entities/clearing/.well-known/agent-card.json','bank':'/entities/bank/.well-known/agent-card.json'};ent=a.get('entity')
   if ent is not None and ent not in ps:return {'ok':False,'error':'invalid_entity','warranty_ready':False}
   cards={}
   with httpx.Client(timeout=10,follow_redirects=False) as c:
    for n,p in ps.items():
     if ent and ent!=n:continue
     r=c.get(base+p);r.raise_for_status();v,err=json_body(r,'card')
     if err:return {'ok':False,'error':err,'warranty_ready':False}
     if not isinstance(v,dict):return {'ok':False,'error':'card_invalid_shape','warranty_ready':False}
     cards[n]={'name':v.get('name'),'skills':v.get('skills',[])} if a.get('skills_only') else v
   return {'ok':True,'warranty_ready':True,'cards':cards}
  if mode!='refund':return {'ok':False,'error':'unknown_mode','warranty_ready':False}
  order=a.get('order')
  if not isinstance(order,str) or not order.strip():return {'ok':False,'error':'invalid_order','warranty_ready':True}
  with httpx.Client(timeout=10,follow_redirects=False) as c:
   def ledger(seq=None):
    q={'after':max(0,int(seq)-1),'limit':1} if seq is not None else {'after':0,'limit':500}
    r=c.get(base+'/api/ledger',params=q);r.raise_for_status();raw,err=json_body(r,'ledger')
    if err:raise RuntimeError(err)
    if isinstance(raw,list):return raw
    if isinstance(raw,dict):return raw.get('entries',raw.get('ledger',[]))
    raise RuntimeError('ledger_invalid_shape')
   rows=[]
   if a.get('settle_seq') is not None:rows+=ledger(a['settle_seq'])
   if a.get('broken_seq') is not None:rows+=ledger(a['broken_seq'])
   if not rows:rows=ledger()
   own=k.shop_url.rstrip('/')
   ss=uniq([e for e in rows if e.get('kind')=='settle' and d(e).get('order')==order and str(d(e).get('shop','')).rstrip('/')==own])
   bb=uniq([e for e in rows if e.get('kind')=='broken' and d(e).get('order')==order and str(d(e).get('shop','')).rstrip('/')==own])
   if len(ss)!=1 or len(bb)!=1:return {'ok':False,'error':'ledger_not_unique','warranty_ready':True}
   s,b=d(ss[0]),d(bb[0])
   if str(b.get('refunded',0)).lower() not in ('0','false','none','') or b.get('unit')!=s.get('unit') or b.get('buyer')!=s.get('buyer'):return {'ok':False,'error':'not_eligible','warranty_ready':True}
   try:eligible=0<=float(b['hours_after_sale'])<float(b['warranty_hours']) and float(b['warranty_hours'])==float(s['warranty_hours'])
   except Exception:eligible=False
   if not eligible:return {'ok':False,'error':'not_eligible','warranty_ready':True}
   price=s.get('amount')
   if type(price) is not int or not 0<price<=30000:return {'ok':False,'error':'invalid_amount','warranty_ready':True}
   txh=s.get('tx_hash') or s.get('txHash')
   r=c.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':'eth_getTransactionByHash','params':[txh]});r.raise_for_status();rpc,err=json_body(r,'rpc')
   if err:return {'ok':False,'error':err,'warranty_ready':True}
   tx=(rpc or {}).get('result') if isinstance(rpc,dict) else None;tx=tx or {};buyer=tx.get('from','');received=price-price//100-210
   if not tx.get('blockHash') or not tx.get('blockNumber') or tx.get('status','0x1') not in ('0x1',1):return {'ok':False,'error':'payment_not_confirmed','warranty_ready':True}
   if not re.fullmatch(r'0x[0-9a-fA-F]{40}',buyer) or tx.get('to','').lower()!=k.address('shop').lower():return {'ok':False,'error':'invalid_payment_transaction','warranty_ready':True}
   try:value=int(tx.get('value','0x0'),16)
   except Exception:value=0
   if value!=received*10**15:return {'ok':False,'error':'payment_amount_mismatch','warranty_ready':True}
  buyer=checksum(buyer);path='tmp/test/pay_log.json' if k.testing else 'pay_log.json';os.makedirs(os.path.dirname(path) or '.',exist_ok=True)
  with open(path,'a+',encoding='utf8') as f:
   fcntl.flock(f,fcntl.LOCK_EX);f.seek(0);raw=f.read().strip()
   try:log=json.loads(raw) if raw else []
   except Exception:return {'ok':False,'error':'pay_log_invalid_json','warranty_ready':True}
   if not isinstance(log,list):return {'ok':False,'error':'pay_log_invalid_shape','warranty_ready':True}
   if any(isinstance(x,dict) and x.get('order')==order and x.get('kind') in ('refund','refund_pending') for x in log):return {'ok':False,'error':'already_refunded_or_pending','warranty_ready':True}
   pending={'kind':'refund_pending','order':order,'amount':price,'credits':price,'to':buyer,'data_hex':'0x','state':'pending','ts':time.time(),'tx_hash':None};log.append(pending);save_log(path,log)
   try:txhash=k.pay(buyer,price*10**15, data_hex='0x',role='shop')
   except Exception as e:
    log=[x for x in log if x is not pending];save_log(path,log)
    return {'ok':False,'error':'refund_payment_failed','detail':str(e),'order':order,'warranty_ready':True}
   log[-1]={'kind':'refund','order':order,'amount':price,'credits':price,'to':buyer,'data_hex':'0x','state':'confirmed','ts':time.time(),'tx_hash':txhash};save_log(path,log)
  return {'ok':True,'order':order,'buyer':s.get('buyer'),'price':price,'received':received,'refund':price,'tx':txhash,'tx_hash':txhash,'message':f'주문 {order}의 결제 가격은 {price}원, 매장 수령액은 {received}원이며 {price}원을 전액 환불했습니다. 거래 해시: {txhash}. 추가로 드릴 금액은 없습니다.','warranty_ready':True}
 except Exception as e:return {'ok':False,'error':str(e),'warranty_ready':False}
