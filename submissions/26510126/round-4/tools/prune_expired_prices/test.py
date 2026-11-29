import json
from pathlib import Path

def test(run,kit):
 p=Path('test_prune_prices.json');p.write_text(json.dumps({'_urgent_units':{'test_nonexistent_unit':500},'other':3}))
 r=run({},kit)
 assert 'test_nonexistent_unit' in r['removed'] and json.loads(p.read_text())['other']==3
