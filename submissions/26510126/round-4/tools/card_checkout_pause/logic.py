import json
from pathlib import Path
def run(args,kit):
 p=Path('test_pause_card.json' if kit.testing else 'card.json')
 if kit.testing:p.write_text(json.dumps({'description':'재고 안내'},ensure_ascii=False))
 d=json.loads(p.read_text()); prefix='현재 서명 결제서 발급을 일시 중지했습니다. 아래 결제서 안내보다 이 공지가 우선입니다.\n'
 if not d.get('description','').startswith(prefix):d['description']=prefix+d.get('description','')
 p.write_text(json.dumps(d,ensure_ascii=False,indent=2));return {'file':str(p),'first_line':d['description'].splitlines()[0]}
