"""Public official ABI and deployed read-only evidence."""
import json,tarfile,io
from discover import get,rpc,ROOT
from probe import call,REG,OWNER
from eth_utils import keccak
from eth_abi import encode,decode
if __name__=='__main__':
    url='https://registry.npmjs.org/@maroo-chain/viem/-/viem-0.5.0.tgz'
    evidence={'package':url,'docs':'https://docs.maroo.io/en/concepts/agents/erc-8004-identity-registry','files':[]}
    with tarfile.open(fileobj=io.BytesIO(get(url)),mode='r:gz') as t:
        for m in t.getmembers():
            if m.isfile() and 'identity' in m.name.lower() and m.size<150000:
                b=t.extractfile(m).read(); name='viem-0.5.0-'+m.name.replace('/','_');(ROOT/name).write_bytes(b);evidence['files'].append(name)
    code=bytes.fromhex(rpc('eth_getCode',[REG,'latest'])[2:])
    evidence['version']=call(REG,'getVersion()',out=['string'])[0]
    evidence['selectors']={s:keccak(text=s)[:4] in code for s in ['register(string)','ownerOf(uint256)','tokenURI(uint256)','getMetadata(uint256,string)','getAgentWallet(uint256)']}
    evidence['probes']={}
    for s,types,args,out in [('ownerOf(uint256)',['uint256'],[0],['address']),('tokenURI(uint256)',['uint256'],[0],['string']),('getAgentWallet(uint256)',['uint256'],[0],['address']),('getMetadata(uint256,string)',['uint256','string'],[0,'agentWallet'],['bytes'])]:
        try:
            v=call(REG,s,types,args,out)[0]; evidence['probes'][s]=v.hex() if isinstance(v,bytes) else v
        except Exception as e:evidence['probes'][s]={'error':str(e)}
    head=rpc('eth_blockNumber',[]); start=hex(max(6372905,int(head,16)-10000))
    evidence['registeredLogs']=rpc('eth_getLogs',[{'address':REG,'fromBlock':start,'toBlock':head,'topics':['0x'+keccak(text='Registered(uint256,string,address)').hex()]}])
    (ROOT/'v1-interface-evidence.json').write_text(json.dumps(evidence,indent=2));print(json.dumps(evidence,indent=2))
