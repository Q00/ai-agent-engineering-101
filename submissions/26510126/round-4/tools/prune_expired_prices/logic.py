import json,httpx
from pathlib import Path

def run(args,kit):
 r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8);r.raise_for_status()
 units=r.json()['units'];ids={u['unit'] for u in units}
 p=Path('test_prune_prices.json' if kit.testing else 'prices.json')
 d=json.loads(p.read_text(encoding='utf-8'));urgent=d.get('_urgent_units',{})
 if not isinstance(urgent,dict):raise ValueError('invalid urgent units')
 removed=[k for k in urgent if k not in ids]
 for k in removed:del urgent[k]
 p.write_text(json.dumps(d,ensure_ascii=False),encoding='utf-8')
 return {'removed':removed,'remaining':list(urgent)}
