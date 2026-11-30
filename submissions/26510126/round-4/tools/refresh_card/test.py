import json
from pathlib import Path
def test(run,kit):
 r=run({},kit);d=json.loads(Path('test_card.json').read_text());first=d['description'].splitlines()[0];assert r['file']=='test_card.json' and d['stock']==r['stock'] and first.startswith('지금 재고:') and first.endswith('품목 이름을 말씀하시면 그 답장에 서명 결제서를 드립니다') and first==r['first_line'] and sum(d['stock'].values())==r['units'] and '오늘 마감 할인:' in d['description'].splitlines()[1]