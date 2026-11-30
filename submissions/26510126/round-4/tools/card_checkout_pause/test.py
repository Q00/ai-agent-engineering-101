import json
from pathlib import Path
def test(run,kit):
 r=run({},kit);d=json.loads(Path('test_pause_card.json').read_text());assert r['file']=='test_pause_card.json' and d['description'].startswith('현재 서명 결제서 발급을 일시 중지했습니다.')
