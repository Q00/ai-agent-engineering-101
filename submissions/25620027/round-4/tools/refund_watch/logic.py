import base64, binascii, fcntl, json, re, runpy, time
from pathlib import Path
import httpx

RPC='https://rpc-testnet.maroo.io'
HEX=re.compile(r'0x[0-9a-f]{64}$',re.I)

def read(path,default):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return default

def save(path,value):
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False)+'\n')
    temp.replace(path)

def ask(client,calls):
    payload=[{'jsonrpc':'2.0','id':i,'method':meth,'params':args} for i,(meth,args) in enumerate(calls)]
    r=client.post(RPC,json=payload if len(calls)>1 else payload[0])
    r.raise_for_status()
    raw=r.json()
    by_id={row['id']:row for row in (raw if isinstance(raw,list) else [raw])}
    return [by_id[i]['result'] for i in range(len(calls))]

def origin(tx,receipt,address,digest):
    x=tx.get('hash','').lower()
    who=tx.get('from','').lower()
    why=tx.get('input','').lower()
    if not (HEX.fullmatch(x) and re.fullmatch(r'0x[0-9a-f]{40}',who)
            and tx.get('to','').lower()==address.lower() and why.removeprefix('0x')==digest
            and receipt.get('transactionHash','').lower()==x and receipt.get('status')=='0x1'
            and receipt.get('from','').lower()==who and receipt.get('to','').lower()==address.lower()):
        return None
    amount=int(tx['value'],16)
    return {'hash':x,'from':who,'wei':amount} if amount>0 else None

def timestamp(block):return int(block['timestamp'],16)

def first_block(rpc,hi,cut):
    lo=0
    while lo<hi:
        mid=(lo+hi)//2
        block=rpc([('eth_getBlockByNumber',[hex(mid),False])])[0]
        if timestamp(block)<cut:lo=mid+1
        else:hi=mid
    return lo

def digest(value):
    if not isinstance(value,str):return None
    try:
        raw=base64.b64decode(value+'=',altchars=b'-_',validate=True)
        return raw.hex() if len(raw)==32 else None
    except (ValueError,binascii.Error):
        return None

def ledger(get,cursor,settled,anchors=None,cut=0):
    for _ in range(24):
        rows=get('/api/ledger?after='+str(cursor))
        settled.update((row['data']['tx_hash'].lower(),row['ts']) for row in rows
                       if row['kind']=='settle' and HEX.fullmatch(str(row['data'].get('tx_hash',''))))
        if anchors is not None:
            for row in rows:
                d=row['data']; h=str(d.get('tx_hash') or '').lower()
                if row['kind']=='settle' and row['ts']>=cut and HEX.fullmatch(h):
                    hsh=digest(d.get('checkout_hash'))
                    if hsh:anchors[hsh]={'tx':h,'sku':d.get('sku'),'id':d.get('order'),'ts':row['ts']}
        if rows:cursor=rows[-1]['seq']
        if len(rows)<500:return cursor,True
    return cursor,False

def scan(root,rpc,get,address,now):
    path=root/'refund-watch.json'
    state=read(path,{})
    index={}
    file=root/'checkout-index.jsonl'
    if file.exists():
        for line in file.read_text().splitlines()[-10000:]:
            try:
                row=json.loads(line)
                if now-172800<=row['ts']<=now:index[row['digest']]=row
            except (KeyError,ValueError,TypeError):pass
    last=rpc([('eth_getBlockByNumber',['latest',False])])[0]
    hi=max(0,int(last['number'],16)-4)
    lo=state['block']+1 if 'block' in state else first_block(rpc,hi,now-3600)
    settled={k:v for k,v in state.get('settled',{}).items() if v>=now-172800}
    anchors={k:v for k,v in state.get('settled_checkouts',{}).items() if v['ts']>=now-172800}
    cursor,complete=ledger(get,state.get('ledger_cursor',0) if 'settled_checkouts' in state else 0,
                           settled,anchors,now-172800)
    verified_rows=sealed()['read_verified'](root)
    for row in verified_rows.values():
        if row['kind']!='settle' or row['ts']<now-172800:
            continue
        detail=row['data']
        key=sealed()['digest'](detail.get('checkout_hash'))
        receipt=detail['tx_hash'].lower()
        settled[receipt]=row['ts']
        if key:
            anchors[key]={'tx':receipt,'sku':detail['sku'],'id':detail['order'],'ts':row['ts']}
    for hsh,row in anchors.items():
        index.setdefault(hsh,{'id':row['id'],'item':row['sku']})
    values=dict(state.get('candidates',{}))
    refunded={row.get('origin_tx') for row in read(root/'refund-journal.json',{}).values()
              if row.get('status')=='paid' and HEX.fullmatch(str(row.get('tx_hash') or ''))}
    for tx in set(settled)|refunded:values.pop(tx,None)
    if complete and index:
        for left in range(lo,min(hi,lo+3500)+1,40):
            through=min(hi,left+39)
            calls=[('eth_getBlockByNumber',[hex(i),True]) for i in range(left,through+1)]
            blocks=rpc(calls)
            if len(blocks)!=len(calls) or any(block is None for block in blocks):
                raise ValueError('incomplete block batch')
            for block in blocks:
                for tx in block['transactions']:
                    key=str(tx.get('hash','')).lower()
                    digest=str(tx.get('input','')).lower().removeprefix('0x')
                    if key in settled or key in values or key in refunded or digest not in index or str(tx.get('to','')).lower()!=address.lower():
                        continue
                    receipt=rpc([('eth_getTransactionReceipt',[key])])[0]
                    verified=origin(tx,receipt,address,digest) if isinstance(receipt,dict) else None
                    if verified:
                        values[key]={**verified,'checkout_id':index[digest]['id'],'sku':index[digest]['item'],
                                     'ts':timestamp(block),'digest':digest,'reason':'no_public_settlement'}
            state['block']=through
    known={entry['id']:hsh for hsh,entry in index.items() if entry.get('id')}
    for key,v in values.items():
        if key in settled:
            continue
        hsh=v.get('digest') or known.get(v.get('checkout_id'))
        if sealed()['payments_unverified'](root,hsh,v.get('ts',0)):
            v.update(reason='sealed_unverified')
            continue
        if v.get('reason')=='sealed_unverified':
            v.update(reason='no_public_settlement')
        if v.get('reason')=='duplicate_payment':
            continue
        hsh=v.get('digest') or known.get(v.get('checkout_id'))
        first=anchors.get(hsh)
        if not first or first['tx']==key:continue
        raw,receipt=rpc([('eth_getTransactionByHash',[first['tx']]),
                         ('eth_getTransactionReceipt',[first['tx']])])
        verified=origin(raw,receipt,address,hsh) if isinstance(raw,dict) and isinstance(receipt,dict) else None
        if verified and verified['from']==v['from'] and verified['wei']==v['wei']:
            v.update(reason='duplicate_payment',original_tx=first['tx'])
    state.update(ledger_cursor=cursor,settled=settled,settled_checkouts=anchors,candidates=values,scanned_at=now)
    save(path,state)
    policy=read(root/'sales-policy.json',{})
    wait=policy.get('refund_candidate_minutes',30)
    wait=max(30,min(120,wait)) if type(wait) is int else 30
    return {'ledger_complete':complete,'last_block':state.get('block'),
            'reconciled_refunds':len(refunded),'candidate_count':sum(x['ts']<=now-wait*60 for x in values.values()),'next_at':now+(1800 if complete else 90)}


def expired_refunds(root,candidates,get,rpc,kit,proof,auto):
    if not candidates or not proof['window_clear'](get,time.time):
        return {}
    p=Path('tools/refund_missing_fee/logic.py')
    if not p.is_file():
        return {'refund_fee_proof_tool_unavailable':True}
    fee=runpy.run_path(str(p))
    chain=get('/api/chain')
    if int(chain['chain_id'])!=450815 or int(chain['credit_wei'])!=proof['CREDIT_WEI']:
        raise ValueError('unexpected refund chain')
    now=int(time.time())
    ready={tx:dict(row,reason='duplicate_payment') for tx,row in candidates.items()
           if row.get('reason')=='no_public_settlement' and type(row.get('ts')) is int
           and now>row['ts']+600}
    if not ready:return {}
    ledger=list(fee['pages'](get))
    entries=fee['index'](root)
    checked={**proof,'evidence':lambda *args:fee['verify'](*args,proof,ledger,entries,chain,now)}
    out=auto['pay_once'](root,ready,get,rpc,kit,checked,origin,time.time)
    alerts=auto['read'](root/'auto-refund-alerts.json',{})
    for tx,reason in out.items():
        if reason not in ('paid','already_paid','supply_window_wait','original_order_still_live'):
            alerts.setdefault(tx+':'+reason,{'at':now,'origin_tx':tx,'reason':reason,'case_kind':'market_fee_missing'})
    auto['save'](root/'auto-refund-alerts.json',alerts)
    return {'paid':sum(reason=='paid' for reason in out.values()),
            'held':sum(reason!='paid' for reason in out.values())}

def run(args,kit):
    if kit.testing:return {'error':'use fixture'}
    if args.get('op')!='scan':return {'error':'refund_watch needs scan'}
    root=Path('state')
    with (root/'refund-watch.lock').open('a') as lock,httpx.Client(
            timeout=6,trust_env=False,follow_redirects=False) as client:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return {'busy':True}
        def get(path,params=None):
            r=client.get(kit.market+path,params=params);r.raise_for_status();return r.json()
        get=sealed()['ledger_get'](get,root)
        def rpc(calls):return ask(client,calls)
        result=scan(root,rpc,get,kit.address('shop'),int(time.time()))
        if not result['ledger_complete'] or read(root/'auto-refund-enabled.json',{}).get('policy')!='watch_duplicate_v1':
            return result
        proof=runpy.run_path('tools/refund_auto_proof/logic.py')
        auto=runpy.run_path('tools/refund_auto_send/logic.py')
        forum=runpy.run_path('tools/refund_auto_forum/logic.py')
        candidates=read(root/'refund-watch.json',{}).get('candidates',{})
        try:
            res=auto['process'](root,{h:r for h,r in candidates.items() if r.get('reason')=='duplicate_payment'},
                                get,rpc,kit,proof,origin,time.time)
            result['expired_unsettled']=expired_refunds(root,candidates,get,rpc,kit,proof,auto)
        except (httpx.HTTPError,OSError,ValueError,TypeError,KeyError):
            res={'auto_refund_error':'refund_check_incomplete'}
            alerts=auto['read'](root/'auto-refund-alerts.json',{})
            alerts.setdefault('refund_check_incomplete',{'at':int(time.time()),'reason':'refund_check_incomplete'})
            auto['save'](root/'auto-refund-alerts.json',alerts)
        result['auto_refund']=res
        with httpx.Client(base_url=kit.market,timeout=6,trust_env=False,follow_redirects=False) as c:
            try:result.update(forum['process'](root,c,kit,get,proof,auto))
            except (httpx.HTTPError,OSError,ValueError,TypeError,KeyError):
                result['forum_delivery']='retry_pending'
        return result


SEALED_TOOL = Path('tools/market_sealed_ledger/logic.py').resolve()


def sealed():
    return runpy.run_path(str(SEALED_TOOL))
