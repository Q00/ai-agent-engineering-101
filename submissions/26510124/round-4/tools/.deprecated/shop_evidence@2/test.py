def test(run,kit):
 r=run({'raw_chars':100},kit)
 assert r['round']==4
 assert isinstance(r['money'],dict) and isinstance(r['units'],list)
 assert 'catalog' in r and 'service' in r
 import json
 from pathlib import Path
 x=json.loads(Path('state/shop/evidence.json').read_text())
 assert 'raw' not in x and x['round']==4
 assert Path('state/shop/observed.json').exists()