import json
from pathlib import Path
def run(args,kit):
 p=Path('test_card.json' if kit.testing else 'card.json')
 d=json.loads(p.read_text(encoding='utf-8')) if p.exists() else {}
 d['description']='동네 가게입니다. 결제서 발급은 안전 점검으로 잠시 중지 중입니다. 실제 재고의 상품명, 측정 등급, 인증서 등급, 남은 기한과 가격을 안내합니다. 보관 및 포장 상태는 확인하지 않았습니다.'
 p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
 return {'file':str(p),'description':d['description']}
