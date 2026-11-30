import json
from pathlib import Path
def test(run,kit):
 r=run({},kit);d=json.loads(Path('test_card.json').read_text());assert r['file']=='test_card.json' and d['stock']==r['stock'] and d['description'].startswith('오늘 마감 할인:') and sum(d['stock'].values())==r['units']