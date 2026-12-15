"""Read-only official sources and RPC discovery; never loads keys."""
import json, urllib.request, pathlib, tarfile, io
from eth_utils import keccak
from eth_abi import decode
ROOT=pathlib.Path(__file__).resolve().parent

def get(url, data=None):
    req=urllib.request.Request(url,data=data,headers={'User-Agent':'Mozilla/5.0 ERC8004-verifier','Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=25) as r:return r.read()

def rpc(method,params):
    d=json.loads(get('https://rpc-testnet.maroo.io',json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params}).encode()))
    if 'error' in d:raise RuntimeError(d['error'])
    return d['result']

if __name__=='__main__':
    pkg=get('https://registry.npmjs.org/@maroo-chain/contracts/-/contracts-0.1.0.tgz')
    with tarfile.open(fileobj=io.BytesIO(pkg),mode='r:gz') as t:
        print('PACKAGE FILES',t.getnames())
        for m in t.getmembers():
            if m.isfile() and ('agent' in m.name.lower() or 'types.sol' in m.name.lower()):
                text=t.extractfile(m).read().decode(); (ROOT/('official-'+m.name.replace('/','_'))).write_text(text,encoding='utf8');print(m.name,text[:16000])
    reg='0x8004000000000000000000000000000000000001'; pre='0x100000000000000000000000000000000000000A'; owner='0x8677be9b47622ab64B74c25F56bac5777F2A0cE2'
    result={'chainId':rpc('eth_chainId',[]),'code':rpc('eth_getCode',[reg,'latest']),'params':rpc('eth_call',[{'to':pre,'data':'0x'+keccak(text='getParams()')[:4].hex()},'latest']),'balance':rpc('eth_getBalance',[owner,'latest']),'latestNonce':rpc('eth_getTransactionCount',[owner,'latest']),'pendingNonce':rpc('eth_getTransactionCount',[owner,'pending'])}
    (ROOT/'discovery.json').write_text(json.dumps(result,indent=2)); print({k:(v if k!='code' else 'bytes='+str(len(v)//2-1)) for k,v in result.items()})
    tree=json.loads(get('https://api.github.com/repos/Hashed-Open-Finance/maroo/git/trees/main?recursive=1'))
    paths=[x['path'] for x in tree.get('tree',[]) if any(s in x['path'].lower() for s in ['identityregistry','iagent.sol','types.sol','erc8004','erc-8004'])];print('SOURCE PATHS',paths);(ROOT/'source-paths.json').write_text(json.dumps(paths,indent=2))
