import json
from pathlib import Path
def run(args,kit):
 d=json.loads(Path('test_checkout_snapshot.json').read_text()); tokens=args.get('tokens',[]); out=[]
 for u in d['inventory'].get('units',[]):
  if tokens and not any(t in u.get('name','') for t in tokens): continue
  out.append({k:u.get(k) for k in ('unit','sku','name','grade','expires_at','cost')}|{'locked':u.get('unit') in d['locks'],'held':u.get('unit') in d['held']})
 return {'frozen_at':d['frozen_at'],'units':out}
