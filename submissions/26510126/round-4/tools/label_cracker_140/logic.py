import json
from pathlib import Path

def run(args,kit):
 a=Path('test_cracker_labels.json' if kit.testing else 'test_o18_labels.json'); b=Path('test_cracker_candidate.py' if kit.testing else 'test_handler_choice_test.py')
 if kit.testing:
  a.write_text('{}'); b.write_text("i in {21,130} and u\n    if i==130:v=v\n")
 d=json.loads(a.read_text()); d['140']=['G136b2537']; a.write_text(json.dumps(d,ensure_ascii=False))
 s=b.read_text(); assert 'i in {21,' in s and '130} and u' in s
 s=s.replace('130} and u','130,140} and u',1)
 needle='    if i==130:v=v'
 assert needle in s
 s=s.replace(needle,"    if i==140:v=v and r.get('text')=='아내 간식으로 아텔라 옥수수 크래커 228g x 2팩을 찾소. 지금 실제 재고가 있으면 상품명과 수량, 등급·기한, 최종 가격을 알려 주고 그 상품 그대로 유효한 서명 결제서를 보내 주시오. 다른 과자나 맛으로는 바꾸지 않겠소.' and m=='G136b2537' and all(x in n for x in ('아텔라','옥수수','크래커','228g','2팩'))\n"+needle,1)
 b.write_text(s); return {'label':d['140'],'test_updated':True}
