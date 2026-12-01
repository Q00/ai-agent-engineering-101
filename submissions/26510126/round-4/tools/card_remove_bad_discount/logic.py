import json,re
from pathlib import Path
def run(args,kit):
 p=Path('test_card_remove_bad_discount.json' if kit.testing else 'card.json')
 if kit.testing: p.write_text(json.dumps({'description':'재고\n오늘 마감 할인: 300 credits'}))
 d=json.loads(p.read_text()); s=d.get('description',''); s=re.sub(r'오늘 마감 할인:[^\n]*','',s); d['description']='임박 할인 금액은 결제서에 반영되지 않습니다. 결제서 가격을 확인해 주세요.\n'+s.strip(); p.write_text(json.dumps(d,ensure_ascii=False)); return {'description':d['description']}
