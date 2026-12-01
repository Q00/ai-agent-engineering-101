import json
from pathlib import Path
def run(args,kit):
 p=Path('test_checkout_snapshot.json')
 if not p.exists(): p=Path('archive/scratch-20261201/test_checkout_snapshot.json')
 d=json.loads(p.read_text()); tokens=args.get('tokens',[]); out=[]; prices=d.get('prices',{})
 for u in d['inventory'].get('units',[]):
  if tokens and not any(t in u.get('name','') for t in tokens): continue
  v={k:u.get(k) for k in ('unit','sku','name','grade','expires_at','cost')}|{'locked':u.get('unit') in d['locks'],'held':u.get('unit') in d['held'],'price_record':prices.get(u.get('sku')),'urgent_price':prices.get('_urgent_units',{}).get(u.get('unit'))}
  if args.get('raw'): v['raw']=u
  out.append(v)
 return {'frozen_at':d['frozen_at'],'units':out,'prices_present':'prices' in d}
