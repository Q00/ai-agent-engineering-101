import json
from pathlib import Path

def run(args,kit):
 d=Path('state/shop'); out={'files':{},'raw_summary':{},'errors':[]}
 for p in sorted(d.rglob('*')) if d.exists() else []:
  if not p.is_file() or p.name in ('evidence_raw.json','observed.json','evidence.json','cards.json'):continue
  if p.suffix!='.json':continue
  try:
   x=json.loads(p.read_text());out['files'][str(p)] = x
  except Exception as e:out['errors'].append(str(p)+':'+str(e))
 p=d/'evidence_raw.json'
 if p.exists():
  try:
   x=json.loads(p.read_text());raw=x.get('raw',{});out['raw_summary']={'observed_at':x.get('observed_at'),'reconciliation':x.get('reconciliation'),'inventory':raw.get('inventory'),'restock':raw.get('restock'),'chain':raw.get('chain'),'rpc_balance':x.get('rpc_balance')}
  except Exception as e:out['errors'].append('raw:'+str(e))
 else:out['errors'].append('raw:missing')
 return out