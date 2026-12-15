"""Read-only exact authorized purchase verification; no credentials or signatures."""
from pathlib import Path
import json, urllib.request, hashlib, sqlite3, datetime
ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent
TX='0xb11fa02daa0655b1276f0bd300f4cf89122a949264d5e9cf1c327a389f4330a2'
UNIT='u-668328692249'
def get(url):
    return json.load(urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'market-verification/1'}),timeout=30))
def rpc(method,params):
    req=urllib.request.Request('https://rpc-testnet.maroo.io',data=json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params}).encode(),headers={'Content-Type':'application/json','User-Agent':'market-verification/1'})
    d=json.load(urllib.request.urlopen(req,timeout=30)); assert 'error' not in d,d
    return d['result']
def save(name,data):
    (OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
intent=json.loads((ROOT/'supply_intent.json').read_text(encoding='utf-8'))
assert intent['state']=='SETTLED' and intent['tx_hash']==TX
observed=[json.loads(s) for s in (ROOT/'logs/react.jsonl').read_text(encoding='utf-8').splitlines()]
obs=next(x for x in reversed(observed) if x.get('action')=='safe_supply_one' and 'SETTLED' in x.get('observation',''))
supply=json.loads(obs['observation'])['result']; inv=supply['inventory']
assert len(inv['units'])==1 and inv['units'][0]['unit']==UNIT
save('supply-observation.json',obs);save('inventory-readback.json',inv);save('supply-intent-readback.json',intent)
receipt=rpc('eth_getTransactionReceipt',[TX]);tx=rpc('eth_getTransactionByHash',[TX]);block=rpc('eth_getBlockByNumber',[receipt['blockNumber'],False]);final=rpc('eth_getBlockByNumber',['finalized',False])
assert receipt['status']=='0x1' and receipt['blockHash']==block['hash']
assert tx['from'].lower()==inv['wallet'].lower() and tx['to'].lower()=='0x1230f5e026d62ca6435d586b10e276d65a937270'
assert int(tx['value'],16)==3190*10**15 and int(tx['chainId'],16)==450815
assert int(final['number'],16)>=int(receipt['blockNumber'],16)
for name,data in [('chain-receipt.json',receipt),('chain-tx.json',tx),('chain-canonical-block.json',block),('chain-finalized-block.json',final)]: save(name,data)
ledger=get('https://market.ourolabs.ai/api/ledger?after=-500');save('ledger-tail.json',ledger)
matched=[x for x in ledger if UNIT in json.dumps(x) and x.get('kind')=='supply'];assert len(matched)==1,matched
save('exact-supply-ledger.json',matched)
con=sqlite3.connect('file:'+str(ROOT/'.kit/gas_budget_guard.sqlite3').replace('\\','/')+'?mode=ro',uri=True);con.row_factory=sqlite3.Row
schema=[dict(x) for x in con.execute("SELECT name,sql FROM sqlite_master WHERE type='table'")]
rows={x['name']:[dict(y) for y in con.execute('SELECT * FROM "'+x['name']+'"')] for x in schema};con.close();save('guard-ledger-readback.json',{'schema':schema,'rows':rows})
card=get('https://prepare-fashion-mono-booking.trycloudflare.com/.well-known/agent-card.json');save('public-card.json',card)
gas=int(receipt['gasUsed'],16)*int(receipt['effectiveGasPrice'],16);value=int(tx['value'],16)
summary={'at':datetime.datetime.now().isoformat(),'status':'REAL_PURCHASE_CHAIN_AND_INVENTORY_CONFIRMED','tx_hash':TX,'unit':UNIT,'sku':'G0026722f','grade':inv['units'][0]['grade'],'cost_credits':3190,'principal_wei':value,'gas_wei':gas,'actual_allin_wei':value+gas,'actual_allin_tokrw':str((value+gas)/10**18),'under_20_tokrw':value+gas<=20*10**18,'finalized':True,'supply_ledger_seq':matched[0].get('seq'),'stock_count':len(inv['units']),'guard_sha256':hashlib.sha256((ROOT/'gas_budget_guard.py').read_bytes()).hexdigest(),'checkout_repair':'Nested certificate schema mismatch discovered; official runtime repair requested; pending independent verification','natural_paid_sale':'NOT_OBSERVED'}
save('purchase-summary.json',summary);print(json.dumps(summary,ensure_ascii=True))
