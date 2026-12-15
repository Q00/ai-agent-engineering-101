import json
from pathlib import Path
def run(args,kit):
 out={}
 for n in ['refund_check','refunds_approved']:
  p=Path('data/'+n+'.json')
  try:
   v=json.loads(p.read_text()); out[n]={'mtime':p.stat().st_mtime,'data':({k:x for k,x in v.items() if k not in ('joins','events','ledger')} if isinstance(v,dict) else v)}
  except (OSError,ValueError) as e: out[n]={'error':str(e)}
 return out
