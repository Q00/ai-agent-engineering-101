import json,time,httpx
from pathlib import Path

def run(args,kit):
    out={'at':int(time.time()),'shop_addr':kit.address('shop'),'errors':[]}
    try:
        r=httpx.get(kit.market+'/api/chain',timeout=15)
        r.raise_for_status(); chain=r.json(); out['chain']=chain
    except Exception as e:
        out['errors'].append('chain: '+str(e))
        Path('state/shop').mkdir(parents=True,exist_ok=True)
        Path('state/shop/balance.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
        return {'ok':False,'errors':out['errors']}
    cw=chain.get('credit_wei')
    if not isinstance(cw,int) or cw<=0: out['errors'].append('chain.credit_wei invalid')
    else: out['credit_wei']=cw
    rpc=chain.get('rpc')
    if not isinstance(rpc,str) or not rpc.startswith('http'): out['errors'].append('chain.rpc invalid')
    else:
        try:
            q={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[out['shop_addr'],'latest']}
            r=httpx.post(rpc,json=q,timeout=15); r.raise_for_status(); rr=r.json(); out['rpc_response']=rr
            val=rr.get('result') if isinstance(rr,dict) else None
            if isinstance(val,str) and val.startswith('0x'): out['balance_wei']=int(val,16)
            else: out['errors'].append('rpc balance result invalid')
        except Exception as e: out['errors'].append('rpc: '+str(e))
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/balance.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
    if out['errors']: return {'ok':False,'errors':out['errors'],'credit_wei':out.get('credit_wei')}
    return {'ok':True,'balance_wei':out['balance_wei'],'credit_wei':out['credit_wei'],'at':out['at']}
