import base64,httpx

def run(args,kit):
    def rpc(method,params):
        r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':method,'params':params},timeout=8);r.raise_for_status();j=r.json();return j.get('result',j.get('error'))
    recovered=[]
    for i in (1,2,3):
        m={'probe':'signature-diagnostic-v'+str(i)}; raw=kit.canon(m); s=base64.b64decode(kit.sign(m,'shop'))
        if len(s)!=65: raise ValueError('invalid signature length')
        p=b'\x19Ethereum Signed Message:\n'+str(len(raw)).encode()+raw
        h=rpc('web3_sha3',['0x'+p.hex()]);v=s[64]+27 if s[64] in (0,1) else s[64]
        out=rpc('eth_call',[{'to':'0x0000000000000000000000000000000000000001','data':h+format(v,'064x')+s[:64].hex()},'latest'])
        recovered.append(out[-40:] if isinstance(out,str) and len(out)==66 else None)
    expected=kit.address('shop')
    return {'recovered':recovered,'expected':expected,'all_same':len(set(recovered))==1,'all_valid':all(x and x.lower()==expected[2:].lower() for x in recovered)}
