import httpx,re,json,os,time,hashlib,fcntl
from eth_utils import to_checksum_address

MAX_FAILED_PAYMENT_REFUND=25000

def load(path,default):
    try:
        with open(path,encoding='utf-8') as f:return json.load(f)
    except (OSError,ValueError):return default

def save(path,value):
    tmp=path+'.tmp'
    with open(tmp,'w',encoding='utf-8') as f:
        json.dump(value,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)

def rpc(client,method,params):
    r=client.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':method,'params':params});r.raise_for_status()
    body=r.json();return body.get('result') if isinstance(body,dict) else None

def verified_failed_payment(tx,receipt,shop,credit_wei,settled_hashes):
    if not isinstance(tx,dict) or not isinstance(receipt,dict) or receipt.get('status')!='0x1':return None
    tx_hash=str(tx.get('hash','')).lower()
    if not re.fullmatch(r'0x[0-9a-f]{64}',tx_hash) or tx_hash in {str(x).lower() for x in settled_hashes}:return None
    payer=str(tx.get('from',''));payee=str(tx.get('to',''))
    if not re.fullmatch(r'0x[0-9a-fA-F]{40}',payer) or payee.lower()!=str(shop).lower():return None
    try:
        wei=int(str(tx.get('value')),16);unit=int(credit_wei)
    except (TypeError,ValueError):return None
    if unit<=0 or wei%unit or not 0<wei//unit<=MAX_FAILED_PAYMENT_REFUND:return None
    # The wallet signer uses web3.py, which rejects a valid all-lowercase
    # address as an invalid transaction field.  Normalize only after the RPC
    # transfer and destination have been verified above.
    return {'payer':to_checksum_address(payer),'wei':wei,'credits':wei//unit,'tx':tx_hash}

def run(args,kit):
    mode=args.get('mode','inspect');tx_hash=str(args.get('tx','')).lower()
    if kit.testing and mode=='test_verify':
        return verified_failed_payment(args.get('transaction'),args.get('receipt'),args.get('shop'),args.get('credit_wei'),args.get('settled_hashes',[]))
    if kit.testing and mode=='test_checksum':
        return {'address':to_checksum_address(str(args.get('address','')))}
    if not re.fullmatch(r'0x[0-9a-f]{64}',tx_hash):return {'error':'invalid transaction hash'}
    with httpx.Client(timeout=12) as client:
        tx=rpc(client,'eth_getTransactionByHash',[tx_hash]);receipt=rpc(client,'eth_getTransactionReceipt',[tx_hash])
        chain=client.get(kit.market.rstrip('/')+'/api/chain');chain.raise_for_status();chain=chain.json()
        settled={str(e.get('tx_hash','')).lower() for e in load('proven-sale-prices.json',{}).get('entries',[]) if isinstance(e,dict)}
        verified=verified_failed_payment(tx,receipt,kit.address('shop'),chain.get('credit_wei'),settled)
        if verified is None:return {'error':'payment is not a verified unsettled incoming transfer'}
        if mode=='inspect':return {'ok':True,'verified_unsettled':True,'credits':verified['credits']}
        if mode!='refund':return {'error':'invalid mode'}
        with open('failed-payment-refunds.lock','a+') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            state=load('failed-payment-refunds.json',{'schema':1,'transactions':{}})
            records=state.get('transactions') if isinstance(state.get('transactions'),dict) else {}
            prior=records.get(tx_hash)
            if isinstance(prior,dict):
                if prior.get('state')=='refunded':return {'ok':True,'already_refunded':True,'credits':prior.get('credits')}
                return {'error':'refund state unresolved; never repay','state':prior.get('state')}
            records[tx_hash]={'state':'paying','credits':verified['credits'],'payer':verified['payer'],'started_at':time.time()}
            state['transactions']=records;save('failed-payment-refunds.json',state)
            marker='0x'+hashlib.sha256(('failed-payment-refund:'+tx_hash).encode()).hexdigest()
            try:refund_tx=kit.pay(verified['payer'],verified['wei'],marker,role='shop')
            except Exception as e:
                # Keep the idempotent paying state, but expose the bounded
                # signer reason.  Returning only the exception class hid a
                # deterministic permission/configuration failure and made
                # chain reconciliation impossible.  Wallet keys and request
                # payloads are never included in this message.
                records[tx_hash].update({'error_type':type(e).__name__,'error_detail':str(e)[:240]})
                save('failed-payment-refunds.json',state)
                return {'error':'refund payment uncertain; never repay','detail':str(e)[:240]}
            records[tx_hash].update({'state':'refunded','refund_tx':refund_tx,'refunded_at':time.time()});save('failed-payment-refunds.json',state)
            return {'ok':True,'refunded':True,'credits':verified['credits'],'refund_tx':refund_tx}
