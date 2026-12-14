import json, os, time, fcntl, httpx
from eth_utils import to_checksum_address

def parse_refunds(raw):
    dec=json.JSONDecoder(); pos=0; out=[]
    while True:
        while pos<len(raw) and raw[pos].isspace(): pos+=1
        if pos==len(raw): return out
        value,pos=dec.raw_decode(raw,pos)
        if not isinstance(value,list) or any(not isinstance(x,dict) for x in value): raise ValueError('invalid refunds file')
        out.extend(value)

def decide(order, settle, broken, our_urls, refunded):
    if not settle or settle.get('order') != order: return False, 'settle not found'
    if settle.get('shop','').rstrip('/') not in {u.rstrip('/') for u in our_urls}: return False, 'other shop'
    if not broken or broken.get('order') != order: return False, 'broken not found'
    try:
        h=float(broken['hours_after_sale']); w=float(settle['warranty_hours'])
        if h < 0 or w <= 0 or h > w: return False, 'outside warranty'
    except (KeyError,TypeError,ValueError): return False, 'invalid warranty'
    if any(x.get('order') == order for x in refunded): return False, 'already refunded'
    return True, 'eligible'

def run(args, kit):
    order=args['order']
    fd=os.open('refunds.json',os.O_RDWR|os.O_CREAT,0o600)
    with os.fdopen(fd,'r+',encoding='utf-8') as f:
        fcntl.flock(f,fcntl.LOCK_EX)
        f.seek(0)
        try: refunds=parse_refunds(f.read())
        except (ValueError,json.JSONDecodeError): return {'refunded':False,'why':'invalid refunds file'}
        if any(x.get('order')==order for x in refunds): return {'refunded':False,'why':'already refunded'}
        with httpx.Client(timeout=12,headers={'authorization':'Bearer '+kit.token('shop')}) as c:
            after=0; settle=None; broken=None; urls={kit.shop_url.rstrip('/')}
            for _ in range(1000):
                r=c.get(kit.market+'/api/ledger',params={'after':after}); r.raise_for_status(); entries=r.json()
                if not isinstance(entries,list): return {'refunded':False,'why':'invalid ledger'}
                if not entries: break
                for e in entries:
                    d=e.get('data') or {}; kind=e.get('kind')
                    if kind=='join' and d.get('name')==kit.name:
                        for k in ('url','shop_url','endpoint','shop'):
                            if isinstance(d.get(k),str) and d[k].startswith('https://'): urls.add(d[k])
                    if d.get('order')==order:
                        if kind=='settle': settle=d
                        elif kind=='broken': broken=d
                after=entries[-1]['seq']
                if len(entries)<500: break
            else: return {'refunded':False,'why':'ledger scan incomplete'}
            ok,why=decide(order,settle,broken,urls,refunds)
            if not ok: return {'refunded':False,'why':why}
            amount=settle.get('amount')
            if not isinstance(amount,int) or isinstance(amount,bool) or not 0<amount<=25000: return {'refunded':False,'why':'invalid amount'}
            chain=c.get(kit.market+'/api/chain'); chain.raise_for_status(); chain=chain.json()
            rpc=chain['rpc']
            if rpc.rstrip('/')!='https://rpc-testnet.maroo.io': return {'refunded':False,'why':'unexpected rpc'}
            txhash=settle.get('tx_hash')
            if not isinstance(txhash,str) or not txhash.startswith('0x'): return {'refunded':False,'why':'missing sale transaction'}
            r=httpx.post(rpc,headers={'user-agent':'httpx'},timeout=12,json={'jsonrpc':'2.0','id':1,'method':'eth_getTransactionByHash','params':[txhash]}); r.raise_for_status(); txdata=r.json().get('result')
            if not isinstance(txdata,dict) or not isinstance(txdata.get('from'),str): return {'refunded':False,'why':'transaction not found'}
            addr=txdata['from'].lower().removeprefix('0x')
            if len(addr)!=40 or any(x not in '0123456789abcdef' for x in addr): return {'refunded':False,'why':'invalid buyer address'}
            to=to_checksum_address('0x'+addr); wei=amount*int(chain['credit_wei'])
            tx=kit.pay(to,wei,'0x',role='shop')
            refunds.append({'order':order,'to':to,'amount':amount,'tx':tx,'at':time.time()})
            f.seek(0); json.dump(refunds,f,ensure_ascii=False); f.truncate(); f.flush(); os.fsync(f.fileno())
            return {'refunded':True,'amount':amount,'tx':tx}
