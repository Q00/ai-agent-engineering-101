import base64,httpx

def run(args,kit):
    message={'probe':'signature-diagnostic-v1'}; raw=kit.canon(message); s=base64.b64decode(kit.sign(message,'shop'))
    if len(s)!=65:return {'valid':False,'sig_length':len(s)}
    p=b'\x19Ethereum Signed Message:\n'+str(len(raw)).encode()+raw
    def rpc(method,params):
        r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':method,'params':params},timeout=8);r.raise_for_status();j=r.json();return j.get('result',j.get('error'))
    h=rpc('web3_sha3',['0x'+p.hex()]);v=s[64]+27 if s[64] in (0,1) else s[64]
    out=rpc('eth_call',[{'to':'0x0000000000000000000000000000000000000001','data':h+format(v,'064x')+s[:64].hex()},'latest'])
    return {'valid':isinstance(out,str) and len(out)==66 and out[-40:].lower()==kit.address('shop')[2:].lower(),'recovered':out,'expected':kit.address('shop'),'v':v}
