import json
from pathlib import Path
def run(args,kit):
 p=Path('test_card.json' if kit.testing else 'card.json');d=json.loads(p.read_text()) if p.exists() else {}
 d['description']='동네 가게입니다. 실제 재고의 상품명, 측정 등급, 인증서 등급, 남은 기한과 가격을 안내합니다. 상품번호를 명확히 지정한 일부 구매 요청에는 서명 결제서를 드리며, 불명확한 조건은 확인이 필요합니다. 보관 및 포장 상태는 확인하지 않았습니다.'
 p.write_text(json.dumps(d,ensure_ascii=False,indent=2));return {'file':str(p),'description':d['description']}
