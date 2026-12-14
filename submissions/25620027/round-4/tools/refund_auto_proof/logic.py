from pathlib import Path
import runpy
import base64,binascii,re

COIN=10**18
SINGLE=30*COIN
DAILY=150*COIN
CREDIT_WEI=10**15
HASH=re.compile(r'0x[0-9a-f]{64}',re.I)

def hash_value(value):
    return value.lower() if isinstance(value,str) and HASH.fullmatch(value) else None

def digest(value):
    if not isinstance(value,str):return None
    raw=value.removeprefix('0x')
    if re.fullmatch(r'[0-9a-f]{64}',raw,re.I):return raw.lower()
    if not re.fullmatch(r'[A-Za-z0-9_-]{43}',value):return None
    try:
        data=base64.b64decode(value+'=',altchars=b'-_',validate=True)
        return data.hex() if len(data)==32 else None
    except (ValueError,binascii.Error):return None

def scope_name(value):
    return str(value or '').strip().casefold().rstrip('/')

def read_ledger(get,key,original,digest_asked,shop_name,shop_url):
    get=sealed()['ledger_get'](get,Path('state'))
    cursor=0;sales=[];seen_payment=False
    aliases={scope_name(shop_name),scope_name(shop_url)}
    for _ in range(2000):
        page=get('/api/ledger?after='+str(cursor))
        if not isinstance(page,list) or len(page)>500:raise ValueError('invalid refund ledger page')
        for row in page:
            seq=row['seq']
            if type(seq) is not int or seq<=cursor:raise ValueError('refund ledger cursor')
            cursor=seq;data=row['data']
            if row['round']!=4:continue
            if row['kind']=='join' and data.get('role')=='shop' and scope_name(data.get('name'))==scope_name(shop_name):
                if data.get('url'):aliases.add(scope_name(data['url']))
            if row['kind'] not in ('settle','refund'):continue
            seen_payment|=any(hash_value(value)==key for value in data.values())
            if row['kind']=='settle' and (hash_value(data.get('tx_hash'))==original or
                                         digest(data.get('checkout_hash'))==digest_asked):
                sales.append({'seq':seq,'data':data})
        if len(page)<500:return sales,seen_payment,aliases,cursor
    raise ValueError('refund ledger incomplete')

def evidence(candidate,tx,get,rpc,shop,shop_name,shop_url,origin):
    original=hash_value(candidate.get('original_tx'))
    d=digest(candidate.get('digest'))
    if not tx or not original or not d or tx==original:return None,'duplicate_unverified'
    sales,seen,aliases,cursor=read_ledger(get,tx,original,d,shop_name,shop_url)
    if seen:return None,'already_settled_or_refunded'
    if len(sales)!=1:return None,'original_settlement_not_unique'
    entry=sales[0];sale=entry['data']
    if (hash_value(sale.get('tx_hash'))!=original or digest(sale.get('checkout_hash'))!=d
            or not scope_name(sale.get('shop')) or scope_name(sale['shop']) not in aliases):
        return None,'original_settlement_mismatch'
    amount,fee=sale.get('amount'),sale.get('shop_fee')
    if type(amount) is not int or type(fee) is not int or not 0<=fee<amount:
        return None,'unknown_settled_amount'
    transfers=[(method,[value]) for value in (original,tx)
               for method in ('eth_getTransactionByHash','eth_getTransactionReceipt')]
    first,first_receipt,second,second_receipt,tip=rpc([*transfers,('eth_blockNumber',[])])
    if not all(isinstance(r,dict) for r in (first,first_receipt,second,second_receipt)):
        return None,'receipt_missing'
    first_paid=origin(first,first_receipt,shop,d)
    second_paid=origin(second,second_receipt,shop,d)
    if not first_paid or not second_paid:
        return None,'recipient_or_receipt_mismatch'
    if (first_paid.get('hash')!=original or second_paid.get('hash')!=tx
            or first_paid.get('from')!=second_paid.get('from')
            or first_paid['wei']!=second_paid['wei'] or second_paid['wei']!=(amount-fee)*CREDIT_WEI
            or first_paid['from'].lower()==shop.lower()):
        return None,'sender_or_amount_mismatch'
    block1=int(first['blockNumber'],16);block2=int(second['blockNumber'],16)
    if block1>block2 or block2>int(tip,16)-4:return None,'chain_confirmation_pending'
    if block1==block2 and int(first['transactionIndex'],16)>=int(second['transactionIndex'],16):
        return None,'original_payment_order_mismatch'
    for raw,receipt in ((first,first_receipt),(second,second_receipt)):
        if raw['blockNumber']!=receipt.get('blockNumber') or not hash_value(raw.get('blockHash')) or raw['blockHash']!=receipt.get('blockHash'):
            return None,'receipt_block_mismatch'
    return {'origin_tx':tx,'original_tx':original,'wei':second_paid['wei'],'to':second_paid['from'],
            'settle_seq':entry['seq'],'ledger_cursor':cursor,'checkout_digest':d,'checkout_id':sale.get('order'),'buyer':sale.get('buyer')},None

def still_unsettled(info,get):
    root=Path('state')
    helper=sealed()
    if helper['payments_unverified'](root,info.get('checkout_digest')):
        return None
    get=helper['ledger_get'](get,root)
    cursor=info['ledger_cursor']
    for _ in range(4):
        page=get('/api/ledger?after='+str(cursor))
        if not isinstance(page,list) or len(page)>500:return False
        for row in page:
            if type(row['seq']) is not int or row['seq']<=cursor:return False
            cursor=row['seq']
            if row['round']!=4 or row['kind'] not in ('settle','refund'):continue
            data=row['data']
            if any(hash_value(v)==info['origin_tx'] for v in data.values()):return False
            if row['kind']=='settle' and digest(data.get('checkout_hash'))==info['checkout_digest']:return False
        if len(page)<500:return True
    return False

def midnight(now):
    return ((int(now)+32400)//86400)*86400-32400

def budget(log,wei,now):
    if type(wei) is not int or not 0<wei<=SINGLE:return 'per_transfer_cap'
    today=midnight(now)
    total=0
    for row in log.values():
        status=row.get('status')
        if status not in ('paid','pending','uncertain','payment_unconfirmed'):continue
        stamp=row.get('paid_at',row.get('ts'))
        if status=='paid' and type(stamp) is int and stamp<today:continue
        amount=row.get('wei')
        if type(amount) is not int or amount<0 or type(stamp) is not int:return 'unverified_journal_total'
        total+=amount
    if total+wei>DAILY:return 'daily_cap'
    return None

def window_clear(get,clock):
    state=get('/api/restock')
    now=clock()
    return (state.get('open') is False and type(state.get('opens_at')) in (int,float)
            and state['opens_at']>now+60 and 180<now%1200<960)

def run(args,kit):
    return {'per_transfer_wei':SINGLE,'daily_wei':DAILY}


SEALED_TOOL = Path('tools/market_sealed_ledger/logic.py').resolve()


def sealed():
    return runpy.run_path(str(SEALED_TOOL))
