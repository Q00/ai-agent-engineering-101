import json
from pathlib import Path

def run(args, kit):
    card = {'name':'Afford Shop','description':'원하시는 상품 SKU, 수량, 희망 가격을 알려 주세요. 식품은 필요한 잔여 소비기한도 알려 주세요. 재고와 조건 확인 후 견적을 드립니다.','skills':[{'id':'quote','name':'상품 견적 문의','description':'SKU 및 수량으로 재고와 견적 문의','tags':['quote','shop']}]}
    Path('card.json').write_text(json.dumps(card, ensure_ascii=False), encoding='utf-8')
    return card
