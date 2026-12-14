import json,httpx
from pathlib import Path
PRIORITY=['G0746760c','G159be1f8','Gab7c8b3d','G0102056d','G02f9f99c','G3c4127d8','G00c60e91','G00b8acf0','Gbdf2bd7b','G5e1cf31d','Gd0204ca5','G53c53244']
SKILLS = [
 {'id': 'product_inquiry', 'name': '상품 문의·주문', 'description': '상품명 또는 SKU와 수량을 보내면 실재고의 등급·남은 기한·가격을 확인하고, 판매 조건에 맞으면 서명 결제서를 안내합니다.', 'tags': ['상품', '재고', '주문'], 'examples': ['갈비탕 재고와 가격, 남은 기한을 알려 주세요.']},
 {'id': 'out_of_stock_alternatives', 'name': '품절·대체 안내', 'description': '요청하신 상품이 품절이면, 가능한 대체 재고나 확인된 입고 정보를 안내합니다.', 'tags': ['품절', '대체'], 'examples': ['품절이면 비슷한 재고가 있나요?']},
 {'id': 'restock_request', 'name': '입고 요청 접수', 'description': '원하는 상품의 입고 희망을 문의할 수 있습니다. 표백제처럼 접수 가능한 품목은 요청을 기록하며, 자동으로 결제하지 않습니다.', 'tags': ['입고', '요청'], 'examples': ['표백제 입고를 요청하고 싶어요.']},
 {'id': 'warranty_info', 'name': '보증 안내', 'description': 'A등급 비식품: 결제 후 72시간 보증, 그 외 보증 없음. 보증 미포함을 요청하면 A등급 비식품도 보증 없음입니다.', 'tags': ['보증', '결제서'], 'examples': ['이 상품은 보증 포함인가요?']},
 {'id': 'payment_refund_help', 'name': '결제·환불 문의', 'description': '결제 문제나 환불 요청을 접수하고 확인합니다. 자동 환불을 약속하지 않습니다.', 'tags': ['결제', '환불'], 'examples': ['결제에 문제가 생겼어요. 확인해 주세요.']},
]
def _label(u):
 n=str(u.get('name','상품'))
 for x in ('동서 둥굴레차','취나물','난각번호 1번 계란','김수미 김치','한상궁김치','햇쌀 국산 백미','UCC 하와이 코나 커피','몽베스트','동원샘물','그릭요거트','연두부','맛있는 두유'):
  if x in n:return {'난각번호 1번 계란':'난각1번 계란 20구','김수미 김치':'총각김치 2kg','한상궁김치':'총각김치 2kg','햇쌀 국산 백미':'햅쌀 2kg','UCC 하와이 코나 커피':'UCC 커피','몽베스트':'몽베스트 생수','동원샘물':'생수','맛있는 두유':'두유'}.get(x,x)
 return n[:22]
def run(args,kit):
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();units=r.json().get('units',[])
 present={str(u.get('sku')):_label(u) for u in units}; ordered=[present[s] for s in PRIORITY if s in present]+[v for s,v in present.items() if s not in PRIORITY]
 products=' · '.join(ordered[:10]) if ordered else '현재 공개 가능한 실재고 없음'
 desc='[온종일마트 · 즉시 checkout_jwt 발급] 보유 인기식품: '+products+' 등. 상품을 문의하면 확인 가능한 등급·남은 기한·가격을 안내하고, 판매 조건에 맞으면 서명 결제서를 발급합니다.'
 card={'name':'온종일마트','description':desc,'skills':SKILLS}
 Path('card.json').write_text(json.dumps(card,ensure_ascii=False,indent=2),encoding='utf-8')
 return {'ok':True,'products':ordered[:10],'description':desc,'sku_count':len(present)}
