import json
from pathlib import Path

def run(args,kit):
 p=Path('card.json')
 d=json.loads(p.read_text(encoding='utf-8'))
 d['description']='동네 가게입니다. 고객이 상품명이나 상품번호를 분명히 말하고 결제서를 요청하면, 실제 재고에서 예약 가능한 한 개를 골라 등급, 인증서 등급, 만료까지 남은 시간(공산품은 기한 없음)과 가격을 안내하며 서명된 결제서를 보냅니다. 조건이 여럿이거나 모호하면 결제서 없이 재고와 가격만 안내합니다. 사이즈, 보관 상태 등은 확인하지 않은 사항으로 밝힙니다.'
 p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
 return {'file':'card.json','description':d['description']}
