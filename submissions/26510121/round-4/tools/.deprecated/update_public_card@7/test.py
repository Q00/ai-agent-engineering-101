import json
from pathlib import Path
def test(run,kit):
 r=run({},kit)
 from shop.presence import PUBLIC_CARD_NAME
 actual=json.loads(Path('card.json').read_text(encoding='utf-8'))
 assert actual==r
 assert actual['name']==PUBLIC_CARD_NAME
 assert 'G3314c8d9' in actual['description']
 assert '수량' in actual['description']
