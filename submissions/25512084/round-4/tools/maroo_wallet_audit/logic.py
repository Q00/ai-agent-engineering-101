import base64, hashlib, json, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import httpx
RPC='https://rpc-testnet.maroo.io'
CREDIT_WEI=10**15

def rpc(c,method,*params):
    r=c.post(RPC,json={'jsonrpc':'2.0','id':1,'method':method,'params':params});r.raise_for_status();j=r.json()
    if 'error' in j: raise ValueError('RPC error')
    return j.get('result')

def credits(v): return int(v)/CREDIT_WEI

def select(rows,unit,iat):
    found=set()
    for v in rows.values():
        try:
            tok=v['jwt']; b=tok.split('.')[1]; p=json.loads(base64.urlsafe_b64decode(b+'='*(-len(b)%4)))
            if p.get('unit')==unit and p.get('iat')==iat: found.add('0x'+hashlib.sha256(tok.encode('ascii')).hexdigest())
        except (KeyError,ValueError,TypeError,IndexError,AttributeError): continue
    return found

def match(block,addr,hashes):
    return [t for t in (block.get('transactions') or []) if (t.get('to') or '').lower()==addr and (t.get('input') or '').lower() in hashes]

def span(first,last,resume):
    if resume is not None and (type(resume) is not int or not first<=resume<=last): raise ValueError('resume_block outside requested window')
    start=first if resume is None else resume
    return start,min(start+599,last)

def run(args,kit):
    mode=args.get('mode','balance').lower()
    if mode=='selftest':
        p=base64.urlsafe_b64encode(b'{"unit":"u-test","iat":123}').decode().rstrip('=');tok='h.'+p+'.s';h='0x'+hashlib.sha256(tok.encode()).hexdigest();tx={'to':'0xAB','input':h}; block={'transactions':[tx,{'to':'0xAA','input':h},{'to':'0xAB','input':h[:10]}]}
        rejected=0
        for bad in (99,801,True,'101'):
            try: span(100,800,bad)
            except ValueError: rejected+=1
        return {'ok':select({'x':{'jwt':tok}},'u-test',123)=={h} and match(block,'0xab',{h})==[tx] and not select({'x':{'jwt':tok}},'u-test',124) and credits(2166*CREDIT_WEI)==2166 and span(100,800,None)==(100,699) and span(100,800,700)==(700,800) and span(100,99,None)==(100,99) and rejected==4}
    addr=(args.get('address') or kit.address('shop')).lower()
    if mode=='checkout':
        addr=kit.address('shop').lower();iat=args.get('iat');unit=args.get('unit')
        if type(iat) is not int or not isinstance(unit,str):return {'ok':False,'error':'unit and iat required'}
        end=args.get('until',int(time.time()))
        if type(end) is not int or end<iat or end-iat>3600:return {'ok':False,'error':'until must be within one hour of iat'}
        try: hashes=select(json.loads(Path('data/unit_holds.json').read_text()),unit,iat)
        except (FileNotFoundError,ValueError,AttributeError): hashes=set()
        if len(hashes)!=1:return {'ok':False,'error':'exactly one distinct cached checkout required','matches':len(hashes)}
    with httpx.Client(timeout=7) as c:
        if mode=='balance':
            wei=int(rpc(c,'eth_getBalance',addr,'latest'),16);return {'ok':True,'balance':{'address':addr,'wei':str(wei),'credits':credits(wei)}}
        if mode not in ('block','scan','checkout'):return {'ok':False,'error':'unknown mode'}
        head=int(rpc(c,'eth_blockNumber'),16)
        if mode=='block':return {'ok':True,'head':head}
        def blk(n,full=False): return rpc(c,'eth_getBlockByNumber',hex(n),full)
        def row(n,b,t):
            val=int(t.get('value','0x0'),16)
            return {'block':n,'hash':t.get('hash'),'from':t.get('from'),'to':t.get('to'),'value_wei':str(val),'value_credits':credits(val),'ts':int(b['timestamp'],16),'input_head':(t.get('input') or '')[:10]}
        if mode=='scan':
            hits=[];start=max(0,head-max(1,min(int(args.get('blocks') or 200),600))+1);low=head
            for n in range(head,start-1,-1):
                low=n;b=blk(n,True) or {}
                hits.extend(row(n,b,t) for t in b.get('transactions',[]) if addr in ((t.get('to') or '').lower(),(t.get('from') or '').lower()))
                if len(hits)>=60:break
            return {'ok':True,'scan':{'head':head,'scanned_from':low,'hits':hits}}
        def lower(ts):
            a=0;z=head+1
            while a<z:
                m=(a+z)//2
                if int(blk(m)['timestamp'],16)<ts:a=m+1
                else:z=m
            return a
        first=lower(iat-30);last=lower(end+1)-1
        try: start,stop=span(first,last,args.get('resume_block'))
        except ValueError as e:return {'ok':False,'error':str(e),'first_block':first,'last_block':last}
        hits=[];missing=[];checked=0;attempted_to=start-1
        deadline=time.monotonic()+65
        def fetch(n):
            try:return n,blk(n,True)
            except (httpx.HTTPError,ValueError):return n,None
        with ThreadPoolExecutor(max_workers=8) as pool:
            for batch in range(start,stop+1,24):
                if time.monotonic()>deadline:break
                for n,b in pool.map(fetch,range(batch,min(batch+24,stop+1))):
                    attempted_to=n
                    if not isinstance(b,dict) or not isinstance(b.get('transactions'),list):missing.append(n);continue
                    checked+=1
                    for t in match(b,addr,hashes):
                        x=row(n,b,t)
                        try:x['receipt_status']=(rpc(c,'eth_getTransactionReceipt',x['hash']) or {}).get('status')
                        except (httpx.HTTPError,ValueError):x['receipt_status']=None
                        hits.append(x)
        return {'ok':True,'chain_head':head,'requested_until':end,'complete_through_chain_head_for_requested_window':start==first and attempted_to==last and not missing,'first_block':first,'last_block':last,'page_from':start,'attempted_to':attempted_to,'blocks_checked':checked,'missing_blocks':missing,'next_block':attempted_to+1 if attempted_to<last else None,'matching_inbound':hits}
