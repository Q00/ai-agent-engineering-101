import json
from pathlib import Path
def run(args, kit):
    notice=args.get('notice','').strip()
    if len(notice)>400: raise ValueError('notice too long')
    desc='원하시는 SKU, 수량, 희망가를 알려 주세요. 식품은 최소 잔여기한도 알려 주세요. 재고와 조건을 확인해 견적을 드립니다.'
    card={'name':'Afford Shop','description':(notice+' '+desc).strip(),'skills':[{'id':'quote','name':'상품 견적 문의','description':'SKU 및 수량으로 재고와 견적 문의','tags':['quote','shop']}]}
    Path('card.json').write_text(json.dumps(card,ensure_ascii=False),encoding='utf-8')
    return card