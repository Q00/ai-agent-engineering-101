import base64, binascii, fcntl, hashlib, json, os, re, runpy, time
from pathlib import Path

import httpx
from eth_utils import to_checksum_address

ORDER=re.compile(r'o-[0-9a-f]{12}$',re.I)
HASH=re.compile(r'0x[0-9a-f]{64}$',re.I)
CAP=500000
APPROVED={
    '0x752776abda5c4f39835bc7acad989f439d014875fe98c8914cc1156c59bb997b':
        (4064,'0x386da30dae8aa438032cf83c600167350c2c9bac',8394,817),
    '0x55fa4fa5292d5fc0bf0d9a06b71e9f48a3b501ca330f04135e1a0769369794fb':
        (4061,'0x87acd3d5b8a97353b37192b4d6598df95e57b89f',9614,815),
}

def read(path,default):
    return json.loads(path.read_bytes()) if path.exists() else default

def save(path,value):
    stage=path.with_suffix('.tmp')
    with stage.open('w') as f:
        json.dump(value,f,ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    stage.replace(path)

def append_ledger(state,fetch,name,origin,now):
    state['shops']=sorted(set(state.get('shops',[]))|{origin.rstrip('/')})
    orders=state.setdefault('orders',{})
    cursor=state.get('cursor',0)
    for _ in range(12):
        rows=fetch('/api/ledger?after='+str(cursor))
        for row in rows:
            d=row['data']; kind=row['kind']
            if kind=='join' and d.get('name')==name and d.get('role')=='shop' and d.get('url'):
                state['shops']=sorted(set(state['shops'])|{d['url'].rstrip('/')})
            order=d.get('order','')
            if (kind not in ('settle','broken') or not ORDER.fullmatch(order)
                    or row['ts']<now-172800 or str(d.get('shop') or '').rstrip('/') not in state['shops']):
                continue
            orders.setdefault(order,{})[kind]=d
        if rows:cursor=rows[-1]['seq']
        state['cursor']=cursor
        if len(rows)<500:return True
    return False

def verify_sale(row,chain):
    sale,broke=row.get('settle'),row.get('broken')
    if not sale or not broke or not HASH.fullmatch(sale.get('tx_hash') or '') or broke.get('refunded'):
        return None
    fields=('order','buyer','unit')
    if any(not sale.get(k) or sale[k]!=broke.get(k) for k in fields):
        return None
    wh,hours=broke.get('warranty_hours'),broke.get('hours_after_sale')
    if type(wh) is not int or wh!=sale.get('warranty_hours') or type(hours) not in (int,float) or not 0<=hours<=wh<=24 or wh==0:
        return None
    credits,fee=sale.get('amount'),sale.get('shop_fee')
    scale=int(chain['credit_wei'])
    if type(credits) is not int or type(fee) is not int or not 0<=fee<credits<=CAP or scale<=0:
        return None
    digest=decode_checkout_hash(sale.get('checkout_hash'))
    if digest is None:
        return None
    return {'order':sale['order'],'origin_tx':sale['tx_hash'].lower(),'digest':digest,'wei':(credits-fee)*scale}

def decode_checkout_hash(value):
    if not isinstance(value,str):return None
    raw=value.removeprefix('0x')
    if re.fullmatch(r'[0-9a-fA-F]{64}',raw):return raw.lower()
    if not re.fullmatch(r'[A-Za-z0-9_-]{43}',value):return None
    try: data=base64.b64decode(value+'=',altchars=b'-_',validate=True)
    except (ValueError,binascii.Error):return None
    return data.hex() if len(data)==32 else None

def verify_payment_origin(proof,payment):
    return (payment and payment['hash']==proof['origin_tx'] and payment['wei']==proof['wei']
            and re.fullmatch(r'0x[0-9a-f]{40}',payment['from']))

def refund_once(root,proof,payment,send,now):
    if not verify_payment_origin(proof,payment):return 'origin_unverified'
    path=root/'refund-journal.json'
    with path.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        log=read(path,{})
        order=proof['order']
        if order in log or any(x.get('origin_tx')==proof['origin_tx'] for x in log.values()):
            return 'already_recorded'
        log[order]={'origin_tx':proof['origin_tx'],'wei':proof['wei'],'status':'pending','ts':now}
        save(path,log)
        data='0x'+hashlib.sha256(('r4-refund:'+order).encode()).hexdigest()
        try:tx=send(payment['from'],proof['wei'],data)
        except Exception:return 'payment_unconfirmed'
        if not isinstance(tx,str) or not HASH.fullmatch(tx):return 'payment_unconfirmed'
        log[order].update(status='paid',tx_hash=tx)
        save(path,log)
        return 'paid'

def warranty(args,kit):
    if kit.testing:return {'error':'use fixture'}
    if args.get('op') not in ('audit','verified'):
        return {'error':'expected audit or verified'}
    now=int(time.time());root=Path('state')
    path=root/'refund-market-evidence.json'
    state=read(path,{})
    watch=runpy.run_path('tools/refund_watch/logic.py')
    with httpx.Client(timeout=6,trust_env=False,follow_redirects=False) as client:
        def get(path):
            r=client.get(kit.market+path);r.raise_for_status();return r.json()
        complete=append_ledger(state,get,kit.name,kit.shop_url,now)
        save(path,state)
        if not complete or args['op']=='audit':
            return {'ledger_complete':complete,'tracked_orders':len(state.get('orders',{}))}
        chain=get('/api/chain')
        if int(chain['chain_id'])!=450815:
            return {'error':'unexpected chain'}
        result={}
        orders=state.get('orders',{})
        requested=args.get('order')
        journal=read(root/'refund-journal.json',{})
        for order,row in list(orders.items()):
            if order in journal or requested and requested!=order:continue
            proof=verify_sale(row,chain)
            if not proof:continue
            raw,receipt=watch['ask'](client,[('eth_getTransactionByHash',[proof['origin_tx']]),
                                            ('eth_getTransactionReceipt',[proof['origin_tx']])])
            if not raw or not receipt:continue
            payment=watch['origin'](raw,receipt,kit.address('shop'),proof['digest'])
            result[order]=refund_once(root,proof,payment,lambda to,wei,data:kit.pay(to,wei,data,role='shop'),now)
            if result[order]=='payment_unconfirmed':
                with (root.parent/'notes.md').open('a') as f:f.write('\n[주인 알림] 환불 송금 상태 확인 필요 · '+order+'\n')
            if len(result)>=3:break
        return {'results':result}

def previous():
    return {'run':warranty,'read':read,'decode_checkout_hash':decode_checkout_hash,'refund_once':refund_once}

def ledger(get,approvals):
    get=sealed()['ledger_get'](get,Path('state'))
    cursor=min(x[0] for x in approvals.values())-1
    found={}; excluded=set()
    for _ in range(24):
        rows=get('/api/ledger?after='+str(cursor))
        for row in rows:
            if row['round']!=4 or row['kind'] not in ('settle','refund'):continue
            data=row['data']
            if row['kind']=='settle':found[row['seq']]=data
            excluded.update(value.lower() for value in data.values()
                            if isinstance(value,str) and value.lower() in approvals)
        if len(rows)<500:return found,excluded
        cursor=rows[-1]['seq']
    raise ValueError('incomplete refund ledger')

def duplicate_proof(tx,approval,sale,source,shop,head,old,watch):
    seq,sender,credits,thread=approval
    digest=old['decode_checkout_hash'](sale.get('checkout_hash'))
    original=str(sale.get('tx_hash') or '').lower()
    if not digest or not re.fullmatch(r'0x[a-f0-9]{64}',original) or original==tx:
        return None
    if sale.get('amount',0)-sale.get('shop_fee',0)!=credits:return None
    incoming,receipt,first,first_receipt=source
    if not all(isinstance(value,dict) for value in source):return None
    match=watch['origin']
    first_payment=match(first,first_receipt,shop,digest)
    duplicate=match(incoming,receipt,shop,digest)
    if first_payment!={'hash':original,'from':sender,'wei':credits*10**15}:return None
    if duplicate!={**first_payment,'hash':tx}:return None
    if not int(first['blockNumber'],16)<=int(incoming['blockNumber'],16)<=head-4:return None
    return {'order':'duplicate:'+tx,'origin_tx':tx,'digest':digest,'wei':duplicate['wei']},duplicate

def process(root,approvals,rows,excluded,rpc,shop,pay,now,old,watch):
    head=int(rpc([('eth_blockNumber',[])])[0],16)
    results={}
    for tx,approval in approvals.items():
        key='duplicate:'+tx
        record=old['read'](root/'refund-journal.json',{}).get(key)
        if record:
            results[tx]={'status':record.get('status'),'tx_hash':record.get('tx_hash')}
            continue
        sale=rows.get(approval[0])
        if sale and ('sealed' in sale or sealed()['payments_unverified'](root,sale.get('checkout_hash'))):
            results[tx]={'status':'sealed_unverified'}
            continue
        if tx in excluded or not sale or not sale.get('tx_hash'):
            results[tx]={'status':'not_refundable'}
            continue
        source=rpc([(method,[value]) for value in (tx,sale['tx_hash']) for method in
                    ('eth_getTransactionByHash','eth_getTransactionReceipt')])
        proof=duplicate_proof(tx,approval,sale,source,shop,head,old,watch)
        if not proof:
            results[tx]={'status':'origin_unverified'}
            continue
        latest,pending=rpc([('eth_getTransactionCount',[shop,tag]) for tag in ('latest','pending')])
        if latest!=pending:return {**results,tx:{'status':'wallet_has_pending_tx'}}
        status=old['refund_once'](root,*proof,lambda to,wei,data:pay(to_checksum_address(to),wei,data),now)
        record=old['read'](root/'refund-journal.json',{}).get(key,{})
        results[tx]={'status':status,'tx_hash':record.get('tx_hash')}
        if status=='payment_unconfirmed':break
    return results

def run(args,kit):
    old=previous()
    if args.get('op')!='refund_once':return old['run'](args,kit)
    if kit.testing:return {'error':'use fixture'}
    requested=args.get('tx_hashes') if 'tx_hashes' in args else [args.get('tx_hash')]
    if not isinstance(requested,list) or not 1<=len(requested)<=2:
        return {'error':'explicit approved duplicate tx_hash required'}
    ids=[str(x or '').lower() for x in requested]
    if len(set(ids))!=len(ids) or any(x not in APPROVED for x in ids):
        return {'error':'explicit approved duplicate tx_hash required'}
    approvals={tx:APPROVED[tx] for tx in ids}
    watch=runpy.run_path('tools/refund_watch/logic.py')
    root=Path('state')
    with httpx.Client(base_url=kit.market,timeout=6,follow_redirects=False,trust_env=False) as c:
        def get(path):
            r=c.get(path);r.raise_for_status();return r.json()
        if int(get('/api/chain')['chain_id'])!=450815:return {'error':'unexpected chain'}
        rows,excluded=ledger(get,approvals)
        result=process(root,approvals,rows,excluded,lambda calls:watch['ask'](c,calls),kit.address('shop'),
                       lambda to,wei,data:kit.pay(to,wei,data,role='shop'),int(time.time()),old,watch)
    for tx,outcome in result.items():
        if outcome.get('status')=='payment_unconfirmed':
            with Path('notes.md').open('a') as f:
                f.write('\n[주인 알림] 중복 결제 환불의 체인 영수증 확인 필요 · '+tx+'\n')
    return {'results':result}


SEALED_TOOL = Path('tools/market_sealed_ledger/logic.py').resolve()


def sealed():
    return runpy.run_path(str(SEALED_TOOL))
