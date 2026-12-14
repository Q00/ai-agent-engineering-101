import runpy
import json
from pathlib import Path

COIN=10**18

def index(root):
    result={}
    with (root/'checkout-index.jsonl').open() as file:
        for line in file:
            try:
                row=json.loads(line)
                if isinstance(row.get('digest'),str):result[row['digest']]=row
            except (TypeError,ValueError):continue
    return result

def verified_buyer(rows,sender,paid):
    names={d['name'] for row in rows for d in (row['data'],)
           if row['kind']=='join' and row.get('round')==4 and d.get('role')=='buyer'
           and str(d.get('pubkey') or '').lower()==sender and row['ts']<=paid+10}
    return next(iter(names)) if len(names)==1 else None

def live_orders(rows,sender,issued,paid):
    buyer=verified_buyer(rows,sender,paid)
    if buyer is None:return []
    return [d['expires'] for row in rows for d in (row['data'],)
            if row['kind']=='order' and row.get('round')==4 and d.get('buyer')==buyer
            and issued-600<=row['ts']<=paid+10 and type(d.get('expires')) is int
            and paid<d['expires']<=row['ts']+605]

def pages(get):
    get=sealed()['ledger_get'](get,Path('state'))
    cursor=0
    for _ in range(2000):
        page=get('/api/ledger?after='+str(cursor))
        if not isinstance(page,list) or len(page)>500:raise ValueError('invalid ledger page')
        for row in page:
            if type(row['seq']) is not int or row['seq']<=cursor:raise ValueError('invalid ledger cursor')
            cursor=row['seq']
            yield row
        if len(page)<500:return
    raise ValueError('incomplete ledger')

def first(lo,hi,predicate):
    while lo<hi:
        middle=(lo+hi)//2
        if predicate(middle):hi=middle
        else:lo=middle+1
    return lo

def no_fee(rpc,origin_tx,checkout,chain,latest):
    sender=origin_tx['from'].lower()
    recipient=chain['market_address'].lower()
    height=int(origin_tx['blockNumber'],16)
    block=lambda n,full=False:rpc([('eth_getBlockByNumber',[hex(n),full])])[0]
    stamp=lambda n:int(block(n)['timestamp'],16)
    nonce=lambda n:int(rpc([('eth_getTransactionCount',[sender,hex(n)])])[0],16)
    start=int(checkout['ts'])
    end=latest
    if height<=1024 or end<height or stamp(height-1024)>=start:return None
    before=first(height-1024,height,lambda n:stamp(n)>=start)-1
    tip=min(end,height+1024)
    through=first(height,tip,lambda n:stamp(n)>=checkout['latest_expiry'])
    if stamp(through)<checkout['latest_expiry']:return None
    lo,hi=nonce(before),nonce(through)
    if not 0<hi-lo<=6:return None
    for i in range(lo,hi):
        found=first(before+1,through,lambda n:nonce(n)>i)
        matching=[tx for tx in block(found,True)['transactions'] if str(tx.get('from')).lower()==sender
                  and int(tx['nonce'],16)==i]
        if len(matching)!=1:return None
        x=matching[0]
        if (str(x.get('to')).lower()==recipient and str(x.get('input')).lower().removeprefix('0x')==checkout['digest']):
            return False
    return True

def verify(candidate,tx,get,rpc,shop,name,url,origin,proof,orders,entries,chain,now):
    if sealed()['payments_unverified'](Path('state'),candidate.get('digest'),candidate.get('ts',0)):
        return None,'sealed_unverified'
    digest=proof['digest'](candidate.get('digest'))
    co=entries.get(digest)
    if not co or co.get('id')!=candidate.get('checkout_id') or co.get('item')!=candidate.get('sku'):
        return None,'unknown_checkout_scope'
    price,issued=co.get('price'),co.get('ts')
    if type(price) is not int or price<0 or type(issued) is not int:
        return None,'unknown_checkout_scope'
    amount,paid_at=candidate.get('wei'),candidate.get('ts')
    if type(amount) is not int or type(paid_at) is not int or not issued<=paid_at<=issued+600:
        return None,'invalid_unsettled_amount_or_time'
    each=price*int(chain['market_fee_bps'])//10000
    expected=(price-each-int(chain['network_fee_credits'])//2)*proof['CREDIT_WEI']
    if not 0<amount==expected or not each or amount>30*COIN:return None,'per_transfer_cap_or_amount_mismatch'
    journal_ts=orders[-1]['seq'] if orders else 0
    for row in orders:
        if row.get('round')!=4 or row['kind'] not in ('settle','refund'):continue
        d=row['data']
        if (any(proof['hash_value'](v)==tx for v in d.values())
                or row['kind']=='settle' and proof['digest'](d.get('checkout_hash'))==digest):
            return None,'already_settled_or_refunded'
    raw,receipt,head=rpc([('eth_getTransactionByHash',[tx]),('eth_getTransactionReceipt',[tx]),('eth_blockNumber',[])])
    if not isinstance(raw,dict) or not isinstance(receipt,dict):return None,'receipt_missing'
    verified=origin(raw,receipt,shop,digest)
    if not verified or verified['hash']!=tx or verified['wei']!=amount or verified['from']==shop.lower():
        return None,'recipient_or_amount_mismatch'
    h=raw.get('blockHash')
    tip=int(head,16)-4
    if (not proof['hash_value'](h) or h!=receipt.get('blockHash') or raw['blockNumber']!=receipt.get('blockNumber')
            or int(raw['blockNumber'],16)>tip):return None,'chain_confirmation_pending'
    block=rpc([('eth_getBlockByNumber',[raw['blockNumber'],False])])[0]
    if block.get('hash')!=h or int(block['timestamp'],16)!=paid_at:return None,'chain_confirmation_pending'
    expiries=live_orders(orders,verified['from'],issued,paid_at)
    if not expiries:return None,'original_order_unverified'
    expiry=max(paid_at+600,*expiries)
    if now<=expiry:return None,'original_order_still_live'
    missing=no_fee(rpc,raw,{**co,'digest':digest,'latest_expiry':expiry},chain,tip)
    if missing is not True:return None,'missing_market_fee_not_proven'
    return {'origin_tx':tx,'wei':amount,'to':verified['from'],'ledger_cursor':journal_ts,
            'checkout_digest':digest,'checkout_id':co['id'],'buyer':verified_buyer(orders,verified['from'],paid_at),'case_kind':'market_fee_missing'},None

def run(args,kit):
    return {'contract':'verified expired checkout with missing market fee'}


SEALED_TOOL = Path('tools/market_sealed_ledger/logic.py').resolve()


def sealed():
    return runpy.run_path(str(SEALED_TOOL))
