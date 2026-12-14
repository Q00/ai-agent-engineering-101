import json
from pathlib import Path

def run(args,kit):
 p=Path('state/shop/evidence_raw.json')
 try:x=json.loads(p.read_text());rows=x['raw']['ledger'];r=x['reconciliation'];assert isinstance(rows,list)
 except Exception as e:return {'error':str(e)}
 matched=[]
 for row in rows:
  data=row.get('data',{})
  if isinstance(data,dict) and any(data.get(k)==kit.name for k in ('shop','seller','author')):matched.append(row)
 files=r.get('files',{});return {'ledger_complete':r.get('ledger_complete'),'shop_events':matched,'files_present':{k:v is not None for k,v in files.items()},'nonce_latest':x.get('rpc_nonce_latest'),'nonce_pending':x.get('rpc_nonce_pending'),'observed_at':x.get('observed_at')}
