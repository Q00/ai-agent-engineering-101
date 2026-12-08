import httpx

def run(args, kit):
    h=args.get('hash','')
    if not isinstance(h,str) or len(h)!=66 or not h.startswith('0x'):
        return {'error':'invalid hash'}
    out={}
    for method in ('eth_getTransactionByHash','eth_getTransactionReceipt'):
        r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':method,'params':[h]},timeout=12)
        out[method]=r.json()
    return out
