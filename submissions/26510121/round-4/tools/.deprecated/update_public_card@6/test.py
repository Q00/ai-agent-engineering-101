import json
from pathlib import Path
def test(run,kit):
 r=run({},kit)
 actual=json.loads(Path('card.json').read_text(encoding='utf-8'))
 assert actual==r
 assert actual['name']=='C00-pang'
 assert 'G3314c8d9' in actual['description']
 assert '수량' in actual['description']
