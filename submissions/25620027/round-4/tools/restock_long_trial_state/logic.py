KLEENEX='Ge7c7a1f6'

def refund_stop(public,journal,shop,trial,aliases=()):
    if not trial:
        return False
    labels={str(v).casefold().rstrip('/') for v in (shop,*aliases)}
    target_keys=set()
    for event in public:
        data=event.get('data',{})
        if event.get('ts',0)<trial['at']:
            continue
        if str(data.get('shop') or data.get('shop_url') or '').casefold().rstrip('/') not in labels:
            continue
        if data.get('sku')==KLEENEX and event.get('kind') in ('refund','refund_settle'):
            return True
        if data.get('sku')==KLEENEX and event.get('kind')=='settle':
            target_keys.update(data[k] for k in ('order','tx_hash','checkout_hash','unit') if data.get(k))
    for key,row in journal.items():
        if row.get('status') not in ('paid','refunded') or (row.get('paid_at') or row.get('ts',0))<trial['at']:
            continue
        if row.get('sku')==KLEENEX or key in target_keys or target_keys.intersection(
                row.get(k) for k in ('order','origin_tx','digest','unit')):
            return True
    return False


def reconcile_trials(state,public,shop,now,aliases=()):
    pending={key:plan for key,plan in state.get('pending',{}).items()
             if now-12*3600<plan['end']}
    confirmed={k:dict(v) for k,v in state.get('confirmed',{}).items()}
    labels={str(v).casefold().rstrip('/') for v in (shop,*aliases)}
    for event in public:
        row=event.get('data') or {}
        if str(row.get('shop') or row.get('shop_url') or '').casefold().rstrip('/') not in labels:
            continue
        if event.get('kind')=='settle':
            prior=confirmed.get(row.get('sku'))
            if prior and type(event.get('ts')) in (float,int) and event['ts']>=prior['at']:
                prior['last_sold']=max(prior.get('last_sold',0),event['ts'])
            continue
        if event.get('kind')!='supply' or not row.get('tx_hash'):
            continue
        for plan in pending.values():
            stamp,sku,qty=event['ts'],row.get('sku'),row.get('qty')
            maximum=plan['orders'].get(sku,0)
            if not (plan['start']<=stamp<=plan['end'] and type(qty) is int and 0<qty<=maximum):
                continue
            if stamp>confirmed.get(sku,{}).get('at',0):
                confirmed[sku]={'at':stamp,'qty':qty,'slot':plan['start'],'tx_hash':row['tx_hash']}
    return {**state,'pending':pending,'confirmed':confirmed}



def run(args,kit):return {'mode':'read-only receipt and refund classification for long trials'}
