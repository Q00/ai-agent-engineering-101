import json
from pathlib import Path

def test(run,kit):
 p=Path('state/shop/evidence_raw.json');p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps({'raw':{'ledger':[{'data':{'shop':kit.name},'kind':'supply'},{'data':{'shop':'other'}}]},'reconciliation':{'ledger_complete':True,'files':{'refunds.json':{}}},'rpc_nonce_latest':{'result':'0x1'},'rpc_nonce_pending':{'result':'0x1'}}))
 r=run({},kit);assert len(r['shop_events'])==1 and r['files_present']['refunds.json'] and r['ledger_complete'] and r['nonce_pending']['result']=='0x1'
