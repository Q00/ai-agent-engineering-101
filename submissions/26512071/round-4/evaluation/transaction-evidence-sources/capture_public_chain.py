"""Read-only public evidence capture. Explicit allowlist; never eth_send*.
Example is somebody else's publicly listed settlement, NOT our sale.
"""
import datetime
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT=Path(__file__).resolve().parent
OUT=ROOT/'rpc-with-useragent'
OUT.mkdir(exist_ok=False)
card=json.loads((ROOT/'chain-card.raw').read_bytes())
ledger=json.loads((ROOT/'public-ledger-tail.raw').read_bytes())
row=next(r for r in reversed(ledger) if r['kind']=='settle' and r.get('round')==4 and r['data'].get('tx_hash'))
txhash=row['data']['tx_hash'];rpc=card['rpc']
allow={'eth_chainId','eth_getTransactionByHash','eth_getTransactionReceipt','eth_getRawTransactionByHash','eth_getBlockByHash','eth_getBlockByNumber','eth_blockNumber'}
answers={};metadata=[]
def get(method,params):
    assert method in allow
    payload=json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params}).encode()
    try:
        req=urllib.request.Request(rpc,data=payload,headers={'Content-Type':'application/json','User-Agent':'Mozilla/5.0'})
        with urllib.request.urlopen(req,timeout=20) as response: raw=response.read();status=response.status
        name='rpc-'+method+'.raw';(OUT/name).write_bytes(raw)
        obj=json.loads(raw);answers[method]=obj
        metadata.append({'method':method,'params':params,'status':status,'file':name,'sha256':hashlib.sha256(raw).hexdigest()})
        return obj.get('result')
    except Exception as exc:
        metadata.append({'method':method,'params':params,'error':type(exc).__name__})
        return None
get('eth_chainId',[])
tx=get('eth_getTransactionByHash',[txhash])
receipt=get('eth_getTransactionReceipt',[txhash])
get('eth_getRawTransactionByHash',[txhash])
get('eth_blockNumber',[])
if receipt:get('eth_getBlockByHash',[receipt['blockHash'],False])
get('eth_getBlockByNumber',['finalized',False])
result={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'rpc':rpc,'ledger_source':'https://market.ourolabs.ai/api/ledger?after=-20','ledger_sha256':hashlib.sha256((ROOT/'public-ledger-tail.raw').read_bytes()).hexdigest(),'public_example_not_own_trade':True,'ledger_seq':row['seq'],'tx_hash':txhash,'results':metadata}
(OUT/'public-chain-readback.json').write_text(json.dumps(result,indent=2),encoding='utf8')
print(json.dumps({'capture':result,'transaction':tx,'receipt':receipt,'raw_response':answers.get('eth_getRawTransactionByHash')},indent=2))
