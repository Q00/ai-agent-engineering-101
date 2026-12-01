import json
from pathlib import Path
def run(args,kit):
 p=Path('test_card_warning.json' if kit.testing else 'card.json')
 if kit.testing: p.write_text(json.dumps({'description':'test'}))
 d=json.loads(p.read_text()); d['description']='주의: 아래 임박 할인 표시는 실제 결제서에 반영되지 않을 수 있습니다. 결제서의 가격을 확인해 주세요.\n'+d.get('description',''); p.write_text(json.dumps(d,ensure_ascii=False)); return {'first_line':d['description'].splitlines()[0]}
