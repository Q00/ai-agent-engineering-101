def test(run,kit):
 r=run({'raw_chars':100},kit)
 assert isinstance(r,dict) and 'errors' in r
 import json
 from pathlib import Path
 e=json.loads(Path('state/shop/evidence.json').read_text()); o=json.loads(Path('state/shop/observed.json').read_text())
 assert e['round']==4 and 'raw' not in e and 'raw' in o
 assert all(x in e for x in ('money','fees','rules','launch'))
 assert 'balance_wei' in e['money']
