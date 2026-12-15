import httpx,json,os,re,fcntl,time

def run(args,kit):
 order=str(args.get('order','')); amount=args.get('amount'); reason=str(args.get('reason','')).strip()
 if not re.fullmatch(r'o-[a-zA-Z0-9]+',order) or not isinstance(amount,int) or isinstance(amount,bool) or amount<=0 or not reason: return {'error':'invalid request'}
 with open('refunds.json','a+') as f:
  fcntl.flock(f,fcntl.LOCK_EX); f.seek(0)
  try: records=json.load(f)
  except (ValueError,TypeError): records={}
  if order in records: return {'error':'already attempted; manual reconciliation required','record':records[order]}
  with httpx.Client(timeout=15) as c:
   r=c.get(kit.market+'/api/ledger',params={'after':-5000}); r.raise_for_status(); entries=r.json()
   matches=[e for e in entries if e.get('kind')=='settle' and e.get('data',{}).get('order')==order and str(e['data'].get('shop','')).rstrip('/') in (kit.shop_url.rstrip('/'),kit.name)]
   if len(matches)!=1: return {'error':'settlement not uniquely verifiable in recent ledger'}
   e=matches[0]; d=e['data']; cap=d.get('amount'); txid=d.get('tx_hash')
   if not isinstance(cap,int) or amount>cap or not txid: return {'error':'amount or transaction invalid'}
   chain=c.get(kit.market+'/api/chain'); chain.raise_for_status(); chain=chain.json(); rpc=chain['rpc']
   if rpc.rstrip('/')!='https://rpc-testnet.maroo.io': return {'error':'unexpected rpc'}
   def call(method,params):
    z=c.post(rpc,json={'jsonrpc':'2.0','id':1,'method':method,'params':params}); z.raise_for_status(); j=z.json(); return j.get('result')
   tx=call('eth_getTransactionByHash',[txid]); receipt=call('eth_getTransactionReceipt',[txid]); scale=int(chain['credit_wei'])
   if not tx or not receipt or int(receipt.get('status','0x0'),16)!=1 or (tx.get('to') or '').lower()!=kit.address('shop').lower() or int(tx.get('value','0x0'),16)!=(cap-int(d.get('shop_fee',cap+1)))*scale: return {'error':'original transfer verification failed'}
   sender=tx.get('from','');
   if not re.fullmatch(r'0x[0-9a-fA-F]{40}',sender): return {'error':'invalid sender'}
   records[order]={'state':'attempting','amount':amount,'recipient':sender,'original_tx':txid,'reason':reason,'at':time.time()}; f.seek(0); f.truncate(); json.dump(records,f); f.flush(); os.fsync(f.fileno())
   try: out=kit.pay(sender,amount*scale,'0x',role='shop')
   except Exception as ex: return {'error':'transfer uncertain; do not retry','detail':str(ex),'record':records[order]}
   records[order]['state']='sent'; records[order]['tx']=out; f.seek(0); f.truncate(); json.dump(records,f); f.flush(); os.fsync(f.fileno()); return records[order]
