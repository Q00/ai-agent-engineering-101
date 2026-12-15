import os,json,re,httpx

def validate(e,urls,tx,receipt,shop,credit,amount):
 d=e.get('data') or {}
 if e.get('kind')!='settle' or e.get('round')!=4 or d.get('shop','').rstrip('/') not in urls: raise ValueError('not our settlement')
 if d.get('sealed'): raise ValueError('sealed settlement unsupported')
 h=str(d.get('tx_hash',''))
 if not re.fullmatch(r'0x[0-9a-fA-F]{64}',h): raise ValueError('missing transaction')
 if not tx or not receipt or str(tx.get('hash','')).lower()!=h.lower() or str(receipt.get('transactionHash','')).lower()!=h.lower(): raise ValueError('transaction mismatch')
 if str(tx.get('to','')).lower()!=shop.lower() or int(receipt.get('status','0x0'),16)!=1: raise ValueError('payment not received')
 sender=tx.get('from','')
 if not re.fullmatch(r'0x[0-9a-fA-F]{40}',sender): raise ValueError('invalid sender')
 paid=int(tx.get('value','0x0'),16)
 if credit<=0 or amount<=0 or amount>100000 or amount*credit>paid: raise ValueError('refund exceeds received payment or limit')
 return sender,paid

def run(args,kit):
 seq=int(args['seq']);amount=int(args['amount']);reason=str(args.get('reason','')).strip()
 if seq<=0 or not reason or len(reason)>500: raise ValueError('seq and reason required')
 with open('our_urls.json',encoding='utf-8') as f: urls=set(x.rstrip('/') for x in json.load(f))
 urls.add(kit.shop_url.rstrip('/'))
 with httpx.Client(timeout=20,headers={'authorization':'Bearer '+kit.token('shop')}) as c:
  r=c.get(kit.market+'/api/ledger',params={'after':seq-1});r.raise_for_status();e=next((x for x in r.json() if x.get('seq')==seq),None)
  if not e: raise ValueError('settlement not found')
  d=e.get('data') or {}
  if d.get('sealed'): raise ValueError('sealed settlement requires manual verification')
  r=c.get(kit.market+'/api/chain');r.raise_for_status();credit=int(r.json()['credit_wei']);h=d.get('tx_hash','')
  if not re.fullmatch(r'0x[0-9a-fA-F]{64}',h): raise ValueError('missing transaction')
  def rpc(method):
   r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':method,'params':[h]},timeout=20);r.raise_for_status();v=r.json()
   if v.get('error'): raise ValueError('RPC error')
   return v.get('result')
  sender,paid=validate(e,urls,rpc('eth_getTransactionByHash'),rpc('eth_getTransactionReceipt'),kit.address('shop'),credit,amount)
 if h.lower()=='0xbc5875c11dfbc2a449eee1ae39e0b81c49e6bd614ba4a07841a1c93425595ccb':
  try:
   with open('refund_53917.json') as f: legacy=json.load(f)
  except FileNotFoundError: legacy=None
  if legacy:return {'verified':True,'blocked':'legacy refund record exists','legacy':legacy}
 item={'seq':seq,'order':d.get('order'),'incoming_tx':h,'recipient':sender,'amount':amount,'reason':reason,'received_wei':str(paid)}
 if not args.get('execute'):return {'verified':True,'preview':item}
 try: lock=open('refunds.lock','x')
 except FileExistsError:return {'verified':True,'blocked':'refund lock exists; inspect before retry'}
 lock.write(str(seq));lock.flush();os.fsync(lock.fileno());lock.close()
 try:
  try:
   with open('refunds.json',encoding='utf-8') as f: records=json.load(f)
  except FileNotFoundError:records=[]
  if not isinstance(records,list):raise ValueError('invalid refund log')
  if any(x.get('seq')==seq or str(x.get('incoming_tx','')).lower()==h.lower() for x in records):return {'verified':True,'blocked':'existing refund or pending attempt'}
  item['status']='sending';records.append(item)
  def save():
   with open('refunds.json','w',encoding='utf-8') as f:json.dump(records,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
  save();item['refund_tx']=kit.pay(sender,amount*credit,'0x',role='shop');item['status']='sent';save()
  return {'verified':True,'refund':item}
 finally:os.remove('refunds.lock')
