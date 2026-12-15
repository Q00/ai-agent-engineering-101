"""Read-only actual kimchi purchase verification. Never pays or signs."""
from pathlib import Path
from decimal import Decimal
import json, urllib.request, hashlib, sqlite3, datetime,time
ROOT=Path(__file__).resolve().parents[3];OUT=Path(__file__).resolve().parent

def get(url):
 return json.load(urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'market-verification/1'}),timeout=30))
def rpc(method,params):
 req=urllib.request.Request('https://rpc-testnet.maroo.io',data=json.dumps({'jsonrpc':'2.0','id':1,'method':method,'params':params}).encode(),headers={'Content-Type':'application/json','User-Agent':'market-verification/1'})
 d=json.load(urllib.request.urlopen(req,timeout=30));assert 'error' not in d,d;return d['result']
def save(name,data):(OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
intent=json.loads((ROOT/'kimchi_supply_intent.json').read_text());assert intent['state']=='SETTLED' and intent['sku']=='G02f9f99c' and intent['qty']==1
TX=intent['tx_hash']
rows=[json.loads(s) for s in (ROOT/'logs/react.jsonl').read_text(encoding='utf8').splitlines()]
obs=next(x for x in reversed(rows) if x.get('action')=='safe_supply_kimchi' and TX in x.get('observation',''))
supply=json.loads(obs['observation'])['result'];assert supply['state']=='SETTLED';inv=supply['inventory'];units=[u for u in inv['units'] if u['sku']=='G02f9f99c'];assert len(units)==1
u=units[0];UNIT=u['unit'];assert u['kind']=='food' and u['expires_at']>time.time() and u['cert']['cert']['unit']==UNIT and u['cert']['cert']['sku']=='G02f9f99c' and u['cert']['sig']
save('supply-observation.json',obs);save('inventory-readback.json',inv);save('supply-intent-readback.json',intent)
receipt=rpc('eth_getTransactionReceipt',[TX]);tx=rpc('eth_getTransactionByHash',[TX]);block=rpc('eth_getBlockByNumber',[receipt['blockNumber'],False]);final=rpc('eth_getBlockByNumber',['finalized',False])
assert receipt['status']=='0x1' and receipt['blockHash']==block['hash'];assert tx['from'].lower()==inv['wallet'].lower() and int(tx['chainId'],16)==450815;assert int(final['number'],16)>=int(receipt['blockNumber'],16)
for name,data in [('chain-receipt.json',receipt),('chain-tx.json',tx),('chain-canonical-block.json',block),('chain-finalized-block.json',final)]:save(name,data)
ledger=get('https://market.ourolabs.ai/api/ledger?after=-500');save('ledger-tail.json',ledger)
matched=[x for x in ledger if UNIT in json.dumps(x) and x.get('kind')=='supply'];assert len(matched)==1,matched;save('exact-supply-ledger.json',matched)
con=sqlite3.connect('file:'+str(ROOT/'.kit/kimchi_one_unit_20261125.sqlite3').replace('\\','/')+'?mode=ro',uri=True);con.row_factory=sqlite3.Row
schema=[dict(x) for x in con.execute("SELECT name,sql FROM sqlite_master WHERE type='table'")];guardrows={x['name']:[dict(y) for y in con.execute('SELECT * FROM "'+x['name']+'"')] for x in schema};con.close();save('guard-ledger-readback.json',{'schema':schema,'rows':guardrows})
pre=json.loads((OUT/'pre-go-manifest.json').read_text());assert all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==pre['sha256'][n] for n in ['checkout_state_v3.json','.kit/gas_budget_guard.sqlite3'])
gas=int(receipt['gasUsed'],16)*int(receipt['effectiveGasPrice'],16);value=int(tx['value'],16);assert value+gas<=20*10**18
summary={'at':datetime.datetime.now().isoformat(),'status':'REAL_PURCHASE_CHAIN_AND_INVENTORY_CONFIRMED','tx_hash':TX,'quote_id':intent['quote_id'],'unit':UNIT,'sku':u['sku'],'grade':u['grade'],'expires_at':u['expires_at'],'remaining_hours':(u['expires_at']-time.time())/3600,'cost_credits':u['cost'],'principal_wei':value,'gas_wei':gas,'actual_allin_wei':value+gas,'actual_allin_tokrw':str(Decimal(value+gas)/Decimal(10**18)),'finalized':True,'supply_ledger_seq':matched[0].get('seq'),'kimchi_stock_count':len(units),'legacy_hashes_unchanged':True,'natural_paid_sale':'NOT_OBSERVED'}
save('purchase-summary.json',summary);print(json.dumps(summary,ensure_ascii=True))
