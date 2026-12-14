"""Read-only Maroo and public-ledger verification for an already issued checkout."""
import re
import runpy

CHAIN_ID=450815
BLOCK_LIMIT=512
DIGEST=re.compile(r'[0-9a-f]{64}')
TX_HASH=re.compile(r'0x[0-9a-f]{64}')


def payment_status(get,rpc,records,now):
    digests={r['digest'] for r in records}
    assert digests and all(DIGEST.fullmatch(d) for d in digests)
    since=min(r['ts'] for r in records)-3
    if since>now or now-since>1805:
        return 'unknown',None
    history=runpy.run_path('tools/supply_ledger/logic.py')['history']
    decode=runpy.run_path('tools/refund_auto_proof/logic.py')['digest']
    complete=False
    for rows,_,complete in history(get,since):
        for row in rows:
            data=row.get('data') or {}
            if row.get('kind')=='settle' and decode(data.get('checkout_hash')) in digests:
                return 'settled',{'seq':row['seq'],'tx_hash':data.get('tx_hash')}
    if not complete:
        return 'unknown',None
    chain,latest,pool=rpc([('eth_chainId',[]),('eth_getBlockByNumber',['latest',False]),('txpool_content',[])])
    if int(chain,16)!=CHAIN_ID or not isinstance(latest,dict) or not isinstance(pool,dict):
        return 'unknown',None
    head=int(latest['number'],16)
    head_stamp=int(latest['timestamp'],16)
    if not now-25<=head_stamp<=now+5:
        return 'unknown',None
    pending=pool_status(pool,digests)
    if pending!='clear':
        return pending,None
    if head<BLOCK_LIMIT:
        return 'unknown',None
    lo=max(0,head-BLOCK_LIMIT)
    floor=rpc([('eth_getBlockByNumber',[hex(lo),False])])[0]
    if int(floor['timestamp'],16)>=since:
        return 'unknown',None
    hi=head
    while hi-lo>1:
        middle=(hi+lo)//2
        row=rpc([('eth_getBlockByNumber',[hex(middle),False])])[0]
        if int(row['timestamp'],16)<since:
            lo=middle
        else:
            hi=middle
    linked=rpc([('eth_getBlockByNumber',[hex(lo),False])])[0]['hash']
    verdict,linked=scan_blocks(rpc,digests,hi,head,linked)
    if verdict!='clear':return verdict,None
    if linked!=latest['hash']:
        return 'unknown',None
    for _ in range(3):
        check,before_sign=rpc([('eth_getBlockByNumber',['latest',False]),('txpool_content',[])])
        pending=pool_status(before_sign,digests)
        if pending!='clear':return pending,None
        if check['hash']==linked:return 'unpaid',None
        new_head=int(check['number'],16)
        if not head<new_head<=head+8:return 'unknown',None
        verdict,linked=scan_blocks(rpc,digests,head+1,new_head,linked)
        if verdict!='clear':return verdict,None
        if check['hash']!=linked:return 'unknown',None
        head=new_head
    return 'unknown',None


def scan_blocks(rpc,digests,first,last,linked):
    for start in range(first,last+1,32):
        end=min(start+32,last+1)
        blocks=rpc([('eth_getBlockByNumber',[hex(height),True]) for height in range(start,end)])
        if len(blocks)!=end-start:return 'unknown',None
        for height,row in zip(range(start,end),blocks):
            if (not isinstance(row,dict) or int(row['number'],16)!=height or row['parentHash']!=linked
                    or not isinstance(row.get('transactions'),list)):
                return 'unknown',None
            linked=row['hash']
            for tx in row['transactions']:
                if not related(tx,digests):continue
                tx_hash=tx['hash'].lower()
                if not TX_HASH.fullmatch(tx_hash):return 'unknown',None
                receipt=rpc([('eth_getTransactionReceipt',[tx_hash])])[0]
                if (not isinstance(receipt,dict) or str(receipt.get('transactionHash') or '').lower()!=tx_hash
                        or receipt.get('blockHash')!=linked):
                    return 'unknown',None
                if receipt.get('status')=='0x1':return 'paid',None
                if receipt.get('status')!='0x0':return 'unknown',None
    return 'clear',linked


def pool_status(pool,digests):
    if not isinstance(pool,dict):return 'unknown'
    for group in ('pending','queued'):
        section=pool.get(group)
        if not isinstance(section,dict):
            return 'unknown'
        for account in section.values():
            if not isinstance(account,dict):
                return 'unknown'
            for tx in account.values():
                if related(tx,digests):
                    return 'pending'
    return 'clear'


def related(tx,digests):
    if not isinstance(tx,dict) or not isinstance(tx.get('input'),str):
        raise ValueError('incomplete transaction data')
    return tx['input'].lower().removeprefix('0x') in digests and int(tx['value'],16)>0


def run(args,kit):
    return {'mode':'read-only checkout payment proof'}
