import fcntl,hashlib,json,os
from pathlib import Path
import httpx
from eth_utils import to_checksum_address

MODE='watch_duplicate_v1'

def read(path,default):
    return json.loads(path.read_bytes()) if path.is_file() else default

def save(path,value):
    tmp=path.with_suffix('.auto-stage')
    with tmp.open('w',encoding='utf-8') as f:
        json.dump(value,f,ensure_ascii=False)
        f.write('\n')
        f.flush();os.fsync(f.fileno())
    tmp.replace(path)
    fd=os.open(path.parent,os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)

def confirmed(tx_hash,row,rpc,shop,proof,origin):
    h=proof['hash_value'](tx_hash)
    if not h:return False
    r,c=rpc([(method,[h]) for method in ('eth_getTransactionByHash','eth_getTransactionReceipt')])
    if not isinstance(r,dict) or not isinstance(c,dict):return False
    found=origin(r,c,row['to'],row['data'].removeprefix('0x'))
    return (found=={'hash':h,'from':shop.lower(),'wei':row['wei']}
            and int(r['nonce'],16)==row['nonce']
            and proof['hash_value'](r.get('blockHash')) is not None and r.get('blockHash')==c.get('blockHash')
            and r.get('blockNumber')==c.get('blockNumber'))

def reconcile_pending(log,path,rpc,shop,proof,origin,clock):
    for row in log.values():
        if row.get('auto_policy')!=MODE or row.get('status')!='pending':continue
        h=row.get('tx_hash')
        if not h:
            tip=int(rpc([('eth_blockNumber',[])])[0],16)
            start=row.get('search_block',row['block_before'])
            end=min(tip,start+39)
            if start>end:continue
            blocks=rpc([('eth_getBlockByNumber',[hex(i),True]) for i in range(start,end+1)])
            if len(blocks)!=end-start+1 or any(not b for b in blocks):continue
            for block in blocks:
                for tx in block['transactions']:
                    if (str(tx.get('from','')).lower()==shop.lower()
                            and int(tx['nonce'],16)==row['nonce']
                            and str(tx.get('input','')).lower()==row['data']):
                        h=proof['hash_value'](tx.get('hash'))
                        if h:row['tx_hash']=h
            if not h:row['search_block']=end+1
            save(path,log)
        if h and confirmed(h,row,rpc,shop,proof,origin):
            row.update(status='paid',paid_at=int(clock()),receipt_verified=True)
            save(path,log)

def reserve(incoming,tx,nonce,head,clock):
    return {**incoming,'status':'pending','auto_policy':MODE,'ts':int(clock()),
            'nonce':nonce,'block_before':head,
            'data':'0x'+hashlib.sha256(('r4-auto-refund:'+tx).encode()).hexdigest()}

def pay_once(root,raw,get,rpc,kit,proof,origin,clock):
    file=root/'refund-journal.json'
    partial={}
    attempts=0
    with file.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        log=read(file,{})
        if not isinstance(log,dict) or any(not isinstance(row,dict) for row in log.values()):
            raise ValueError('invalid refund journal')
        shop=kit.address('shop')
        reconcile_pending(log,file,rpc,shop,proof,origin,clock)
        handled={proof['hash_value'](v.get('origin_tx')):v.get('status') for v in log.values()
                 if proof['hash_value'](v.get('origin_tx'))}
        for key,candidate in raw.items():
            tx=proof['hash_value'](key)
            if not tx:continue
            # Only explicitly reviewed hashes are excluded; other proof delays retry normally.
            skip=read(root/'refund-order-inverted-review.json',{'hashes':[]})
            if not isinstance(skip,dict) or set(skip)!={'hashes'} or not isinstance(skip['hashes'],list):
                raise ValueError('invalid order-inverted review list')
            reviewed={'0x8f9ab37caab3dba1a7387a7c3f56f7e69b7baf00b74c30a0237dbf6f93575fa0', '0xb7b2b8680ac79ae4be17099b806eadd0795c3240cff9fdcee5910ce71926b70c', '0x90cb28078607e3006bb5b4555619845cf4e5da7d5604323905a0c8648acc908e'}
            if skip['hashes'] and (len(skip['hashes'])!=3 or set(skip['hashes'])!=reviewed):
                raise ValueError('invalid order-inverted review hash')
            if tx in skip['hashes']:continue
            record='duplicate:'+tx
            if tx in handled or record in log:
                status=handled.get(tx) or log.get(record,{}).get('status')
                if status=='paid' and log.get(record,{}).get('auto_policy')==MODE:continue
                partial[tx]='already_paid' if status=='paid' else 'transfer_already_recorded'
                continue
            if not isinstance(candidate,dict) or candidate.get('reason')!='duplicate_payment':
                partial[tx]='original_settlement_not_verified'
                continue
            if not proof['window_clear'](get,clock):
                partial[tx]='supply_window_wait'
                continue
            if attempts>=3:break
            attempts+=1
            try:
                info,reason=proof['evidence'](candidate,tx,get,rpc,shop,kit.name,kit.shop_url,origin)
            except (httpx.HTTPError,OSError,ValueError,KeyError,TypeError):
                partial[tx]='ledger_or_receipt_unavailable'
                continue
            if not info:
                partial[tx]=reason
                continue
            reason=proof['budget'](log,info['wei'],clock())
            if reason:
                partial[tx]=reason
                continue
            if any(row.get('status') in ('pending','uncertain','payment_unconfirmed')
                   and row.get('ts',0)>clock()-180 for row in log.values()):
                partial[tx]='unconfirmed_refund_needs_review'
                continue
            if not proof['still_unsettled'](info,get):
                partial[tx]='settlement_changed'
                continue
            latest,pending,head=rpc([('eth_getTransactionCount',[shop,'latest']),
                                     ('eth_getTransactionCount',[shop,'pending']),('eth_blockNumber',[])])
            if latest!=pending:
                partial[tx]='wallet_has_pending_tx'
                break
            if not proof['window_clear'](get,clock):
                partial[tx]='supply_window_wait'
                break
            row=reserve(info,tx,int(latest,16),int(head,16),clock)
            log[record]=row
            save(file,log)
            try:
                result=kit.pay(to_checksum_address(row['to']),row['wei'],row['data'],role='shop')
            except Exception:
                partial[tx]='send_unconfirmed'
                break
            h=proof['hash_value'](result)
            if not h:
                partial[tx]='send_unconfirmed'
                break
            row['tx_hash']=h
            save(file,log)
            try: verified=confirmed(h,row,rpc,shop,proof,origin)
            except (httpx.HTTPError,OSError,ValueError,KeyError,TypeError): verified=False
            if verified:
                row.update(status='paid',paid_at=int(clock()),receipt_verified=True)
                save(file,log)
                partial[tx]='paid'
            else:
                partial[tx]='send_unconfirmed'
            break
    return partial

def process(root,candidates,get,rpc,kit,proof,origin,clock):
    path=root/'auto-refund-alerts.json'
    chain=get('/api/chain')
    if int(chain['chain_id'])!=450815 or int(chain['credit_wei'])!=proof['CREDIT_WEI']:
        raise ValueError('unexpected refund chain')
    results=pay_once(root,candidates,get,rpc,kit,proof,origin,clock)
    if results:
        alerts=read(path,{})
        for tx,reason in results.items():
            if reason=='paid':continue
            key=tx+':'+reason
            alerts.setdefault(key,{'at':int(clock()),'origin_tx':tx,'reason':reason})
        save(path,alerts)
    return {'paid':sum(r=='paid' for r in results.values()),
            'held':sum(r!='paid' for r in results.values())}

def run(args,kit):
    return {'purpose':'validated duplicate refund controller for refund_watch'}
