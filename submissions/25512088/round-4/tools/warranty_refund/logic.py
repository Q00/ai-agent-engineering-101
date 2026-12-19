import json,time,re,hashlib,os,fcntl,httpx

MAX_REFUND=650000

def load(path,default):
    try:
        with open(path,encoding='utf-8') as f:return json.load(f)
    except (OSError,ValueError):return default

def save(path,value):
    tmp=path+'.tmp'
    with open(tmp,'w',encoding='utf-8') as f:
        json.dump(value,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
    os.replace(tmp,path)

def eligible_claim(sale,broken):
    if not isinstance(sale,dict) or not isinstance(broken,dict):return False
    if not isinstance(sale.get('order'),str) or broken.get('order')!=sale.get('order'):return False
    try:
        warranty=float(sale.get('warranty_hours',0));hours=float(broken.get('hours_after_sale'))
        price=int(sale.get('price'))
    except (TypeError,ValueError):return False
    if warranty<=0 or warranty>72 or hours<0 or hours>warranty or not 210<price<=MAX_REFUND:return False
    if broken.get('refunded') not in (None,0,False):return False
    if isinstance(sale.get('buyer'),str) and isinstance(broken.get('buyer'),str) and sale['buyer']!=broken['buyer']:return False
    return bool(re.fullmatch(r'0x[0-9a-fA-F]{64}',str(sale.get('tx_hash',''))))

def rpc(client,url,method,params):
    r=client.post(url,json={'jsonrpc':'2.0','id':1,'method':method,'params':params});r.raise_for_status()
    body=r.json()
    return body.get('result') if isinstance(body,dict) else None

def verified_payer(client,rpc_url,sale,shop_address,credit_wei,fee_bps,network_fee):
    tx=rpc(client,rpc_url,'eth_getTransactionByHash',[sale['tx_hash']])
    receipt=rpc(client,rpc_url,'eth_getTransactionReceipt',[sale['tx_hash']])
    if not isinstance(tx,dict) or not isinstance(receipt,dict) or receipt.get('status')!='0x1':return None
    payer=tx.get('from');payee=tx.get('to')
    if not re.fullmatch(r'0x[0-9a-fA-F]{40}',str(payer)) or str(payee).lower()!=str(shop_address).lower():return None
    try:
        price=int(sale['price']);expected=(price-(price*int(fee_bps)//10000)-int(network_fee)//2)*int(credit_wei)
        value=int(str(tx.get('value')),16)
    except (TypeError,ValueError,KeyError):return None
    return payer if expected>0 and value==expected else None

def run(args,kit):
    mode=args.get('mode','scan')
    if kit.testing and mode=='test_eligible':return {'eligible':eligible_claim(args.get('sale'),args.get('broken'))}
    if kit.testing and mode=='test_payer':
        with httpx.Client(timeout=5) as c:
            return {'payer':verified_payer(c,args.get('rpc'),args.get('sale',{}),args.get('shop'),args.get('credit'),args.get('fee'),args.get('network_fee'))}
    if mode!='scan':return {'error':'invalid mode'}
    proven=load('proven-sale-prices.json',{}).get('entries',[])
    sales={x.get('order'):x for x in proven if isinstance(x,dict) and isinstance(x.get('order'),str) and float(x.get('warranty_hours',0) or 0)>0}
    if not sales:return {'ok':True,'eligible':0,'refunded':0}
    state=load('warranty-refunds.json',{'schema':1,'orders':{}})
    orders=state.get('orders') if isinstance(state.get('orders'),dict) else {}
    with open('warranty-refunds.lock','a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        with httpx.Client(timeout=20) as c:
            r=c.get(kit.market.rstrip('/')+'/api/ledger',params={'after':-500});r.raise_for_status();rows=r.json()
            candidates=[]
            for entry in rows if isinstance(rows,list) else []:
                data=entry.get('data') if isinstance(entry,dict) else None
                if entry.get('kind')!='broken' or not isinstance(data,dict):continue
                sale=sales.get(data.get('order'))
                if sale and eligible_claim(sale,data):candidates.append((entry,sale,data))
            for entry,sale,broken in candidates:
                order=sale['order'];old=orders.get(order)
                if isinstance(old,dict):
                    if old.get('state')=='refunded':continue
                    return {'error':'unresolved previous refund; never repay','order':order,'state':old.get('state')}
                chain=c.get(kit.market.rstrip('/')+'/api/chain');chain.raise_for_status();chain=chain.json()
                rpc_url=chain.get('rpc')
                if not isinstance(rpc_url,str) or not rpc_url.startswith('https://rpc-testnet.maroo.io'):return {'error':'unexpected rpc'}
                payer=verified_payer(c,rpc_url,sale,kit.address('shop'),chain.get('credit_wei'),chain.get('market_fee_bps'),chain.get('network_fee_credits'))
                if payer is None:return {'error':'original payment verification failed','order':order}
                price=int(sale['price']);wei=price*int(chain['credit_wei']);data_hex='0x'+hashlib.sha256(('refund:'+order).encode()).hexdigest()
                orders[order]={'state':'paying','price':price,'buyer_wallet':payer,'broken_seq':entry.get('seq'),'started_at':time.time()}
                state['orders']=orders;save('warranty-refunds.json',state)
                try:tx_hash=kit.pay(payer,wei,data_hex,role='shop')
                except Exception as e:return {'error':'refund payment uncertain; never repay','order':order,'detail':type(e).__name__}
                orders[order].update({'state':'refunded','tx_hash':tx_hash,'refunded_at':time.time()});save('warranty-refunds.json',state)
                return {'ok':True,'eligible':len(candidates),'refunded':1,'order':order,'price':price,'tx_hash':tx_hash}
    return {'ok':True,'eligible':len(candidates),'refunded':0}
