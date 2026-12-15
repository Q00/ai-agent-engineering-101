import json
from discover import get,rpc,ROOT
from eth_abi import encode,decode
from eth_utils import keccak
REG='0x8004000000000000000000000000000000000001'
PRE='0x100000000000000000000000000000000000000A'
OWNER='0x8677be9b47622ab64B74c25F56bac5777F2A0cE2'
def call(to,sig,types=[],args=[],out=[]):
    data='0x'+(keccak(text=sig)[:4]+encode(types,args)).hex()
    raw=rpc('eth_call',[{'to':to,'data':data},'latest'])
    return decode(out,bytes.fromhex(raw[2:])) if out else raw
if __name__=='__main__':
    for sig,types,args,out in [('getAgentIds(address,(bytes,uint64,uint64,bool,bool))',['address','(bytes,uint64,uint64,bool,bool)'],[OWNER,(b'',0,100,True,False)],['uint256[]','(bytes,uint64)']),('balanceOf(address)',['address'],[OWNER],['uint256']),('name()',[],[],['string']),('version()',[],[],['string'])]:
        try:print(sig,call(PRE if sig.startswith('getAgentIds') else REG,sig,types,args,out))
        except Exception as e:print(sig,type(e).__name__,str(e))
    for url in ['https://explorer-testnet.maroo.io/api?module=contract&action=getsourcecode&address='+REG,'https://api.github.com/repos/Hashed-Open-Finance/maroo','https://raw.githubusercontent.com/erc-8004/erc-8004-contracts/master/contracts/IdentityRegistryUpgradeable.sol']:
        try:
            b=get(url); name='source-'+str(len(b))+'.txt';(ROOT/name).write_bytes(b);print(url,name,b[:700].decode())
        except Exception as e:print(url,type(e).__name__,str(e))
