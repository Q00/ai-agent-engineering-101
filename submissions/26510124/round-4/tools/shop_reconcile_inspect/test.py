def test(run,kit):
 import json
 from pathlib import Path
 p=Path('state/shop');p.mkdir(parents=True,exist_ok=True)
 (p/'refunds.json').write_text(json.dumps([{'id':'r','tx_hash':'0x'+'0'*64}]))
 assert run({'file':'refunds.json'},kit)['items'][0]['id']=='r'
 assert run({'file':'../x.json'},kit)['error']=='invalid path'
 assert 'refunds.json' in run({},kit)['files']
