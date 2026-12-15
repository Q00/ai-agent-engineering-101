"""Independent read-only chain/ledger verification of the actual pilot."""
from pathlib import Path
from decimal import Decimal
import json,httpx,sqlite3,time,hashlib
ROOT=Path(__file__).resolve().parents[3];OUT=Path(__file__).resolve().parent

def rpc(m,p):
 r=httpx.post('https://rpc-testnet.maroo.io',json={'jsonrpc':'2.0','id':1,'method':m,'params':p},headers={'User-Agent':'market-verification/1'},timeout=30);r.raise_for_status();d=r.json();assert 'error' not in d,d;return d['result']
def save(n,d):(OUT/n).write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
i=json.loads((ROOT/'kimchi_supply_intent.json').read_text());assert i['state']=='SETTLED' and i['sku']=='G02f9f99c' and i['qty']==1
h=i['tx_hash'];u=i['result']['units'][0];assert u['sku']=='G02f9f99c';r=rpc('eth_getTransactionReceipt',[h]);t=rpc('eth_getTransactionByHash',[h]);b=rpc('eth_getBlockByNumber',[r['blockNumber'],False]);f=rpc('eth_getBlockByNumber',['finalized',False])
assert r['status']=='0x1' and r['blockHash']==b['hash'] and int(f['number'],16)>=int(r['blockNumber'],16)
assert t['from'].lower()=='0x8677be9b47622ab64b74c25f56bac5777f2a0ce2' and t['to'].lower()=='0x1230f5e026d62ca6435d586b10e276d65a937270' and int(t['chainId'],16)==450815
v=int(t['value'],16);g=int(r['gasUsed'],16)*int(r['effectiveGasPrice'],16);assert v==i['result']['total']*10**15 and v+g<=20*10**18
for n,x in [('chain-receipt.json',r),('chain-tx.json',t),('chain-canonical-block.json',b),('chain-finalized-block.json',f)]:save(n,x)
lr=httpx.get('https://market.ourolabs.ai/api/ledger?after=-500',headers={'User-Agent':'market-verification/1'},timeout=30);lr.raise_for_status();ledger=lr.json();save('ledger-tail.json',ledger);matched=[x for x in ledger if x.get('kind')=='supply' and u['unit'] in json.dumps(x)];assert len(matched)==1,matched;save('exact-supply-ledger.json',matched)
c=sqlite3.connect('file:'+str(ROOT/'.kit/kimchi_one_unit_20261125.sqlite3').replace('\\','/')+'?mode=ro',uri=True);c.row_factory=sqlite3.Row;tables=[x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE type='table'")];rows={n:[dict(x) for x in c.execute('SELECT * FROM '+n)] for n in tables};c.close();save('guard-ledger-readback.json',rows)
pre=json.loads((OUT/'pre-go-manifest.json').read_text());assert all(hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==pre['sha256'][n] for n in ['checkout_state_v3.json','.kit/gas_budget_guard.sqlite3'])
summary={'status':'REAL_PURCHASE_CHAIN_FINALIZED_AND_PUBLIC_SUPPLY_LEDGER_VERIFIED','tx_hash':h,'quote_id':i['quote_id'],'unit':u['unit'],'sku':u['sku'],'grade_at_supply':u['grade'],'expires_at':u['expires_at'],'remaining_hours':(u['expires_at']-time.time())/3600,'goods_credits':u['cost'],'total_goods_and_storage_credits':i['result']['total'],'principal_wei':v,'gas_wei':g,'actual_allin_wei':v+g,'actual_allin_tokrw':str(Decimal(v+g)/10**18),'under_20':True,'finalized':True,'supply_ledger_seq':matched[0].get('seq'),'legacy_hashes_unchanged':True,'first_paid_sale':'NOT_OBSERVED'};save('purchase-summary.json',summary);print(json.dumps(summary,indent=2))
