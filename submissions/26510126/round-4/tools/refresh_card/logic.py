import json
from pathlib import Path
def run(args,kit):
 p=Path('card.json');d=json.loads(p.read_text(encoding='utf-8'));d['description']='동네 가게입니다. 실제 재고의 상품명, 등급, 인증서 등급, 남은 기한과 가격을 확인해 안내합니다. 현재 결제서 발급과 예약은 안전 점검 중입니다.';p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8');return {'file':'card.json','description':d['description']}
