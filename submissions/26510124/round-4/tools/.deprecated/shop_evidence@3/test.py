def test(run,kit):
 r=run({'raw_chars':100},kit)
 assert isinstance(r,dict) and 'errors' in r
 from pathlib import Path
 import json
 assert Path('state/shop/observed.json').exists()
 x=json.loads(Path('state/shop/evidence.json').read_text())
 assert x['round']==4 and 'raw' not in x
 assert isinstance(x['money'],dict) and 'balance_wei' in x['money']
