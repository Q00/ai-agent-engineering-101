import fcntl,json,runpy
from collections import Counter
from pathlib import Path

TV='G7f82f04e'
SELL={'A':194000,'B':180000}


def orders(queue,items,raw,surge,sales,receipts,slot,now):
    return {}


def price_allows(body,chain):
    gst=body.get('goods')
    units=body.get('units') or []
    if type(gst) is not int or gst<=0 or len(units)!=1:return False
    grade=units[0].get('grade')
    price=SELL.get(grade)
    if not price:return False
    network=(chain['network_fee_credits']+1)//2
    fee=(price*chain['market_fee_bps']+9999)//10000+network
    gas=(205*10**15+chain['credit_wei']-1)//chain['credit_wei']
    return price>=gst+fee+gas


def paying(reservation,root,key,slot,now,qty):
    return False


def finish(reservation,root,key,now,slot,receipt=None,units=None,uncertain=False):
    if uncertain:return None
    with reservation['book'](root,True) as queue:
        row=queue[key]
        if row['status']!='paying':return None
        if not receipt:
            row.update(status='confirmed',slot=slot+1200)
            return None
        sku=row['sku']
        if len(units or ())!=receipt['qty']:
            # Keep the payment locked until authenticated inventory exposes the entire lot.
            return None
        ids=[u['unit'] for u in units]
        c=sku==TV and any(u.get('grade') not in ('A','B') for u in units)
        expiry=(2**53 if c else min(now+1800,*(u.get('expires_at') or now+1800 for u in units)))
        notice=dict(status='hold_c' if c else 'ready',task=row['task'],sku=sku,units=ids,
                    bought=receipt['qty'],at=now,expires=expiry,tx_hash=receipt['tx_hash'])
        row.update(notice)
        if receipt['qty']<row['qty']:
            rest=row['qty']-receipt['qty']
            queue[key+':'+str(slot)]=dict(task=row['task'],sku=sku,customer=row['customer'],qty=rest,
                        slot=slot+1200,at=now,expires=now+10800,status='confirmed',units=[])
    if c:
        with (root.parent/'notes.md').open('a') as notes:
            notes.write(f'\n[주인 알림] 예약 TV {sku}가 C등급 또는 확인 불가 상태로 입고돼 판매 보류. {receipt["tx_hash"]}\n')
    else:
        path=root/'checkout-reservations.json'
        with (root/'checkout-reservations.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            holds=reservation['read'](path,{})
            for u in units:
                holds[u['unit']]={'task':row['task'],'until':expiry,'sku':sku,'grade':u.get('grade')}
            temp=path.with_name('checkout-reservations.preorder.new')
            temp.write_text(json.dumps(holds,ensure_ascii=False)+'\n')
            temp.replace(path)
    return notice


def recover(reservation,root,inv,receipts,now):
    notices=[]
    live={u['unit']:u for u in inv if u.get('unit')}
    with reservation['book'](root) as queue:
        pending={k:r for k,r in queue.items() if r['status']=='paying'}
    for key,row in pending.items():
        match=[r for r in receipts if r['sku']==row['sku'] and
               row['sent_at']<=r['ts']<=row['pay_slot']+180 and r['qty']==row['ordered_qty']]
        if len(match)==1:
            receipt=match[0]
            units=[live[uid] for uid in receipt.get('units',[]) if uid in live]
            ready=finish(reservation,root,key,now,row['pay_slot'],receipt,units)
            if ready:notices.append(ready)
    return notices


def run(args,kit):
    return {'reservation':'closed','tv_max':0,'tv_prices':SELL}
