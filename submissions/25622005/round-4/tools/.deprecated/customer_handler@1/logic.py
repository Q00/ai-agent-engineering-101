import httpx, json, re

def run(args, kit):
    text=args.get('text','')
    # Keep the first response useful without inventing stock or prices.
    if any(w in text.lower() for w in ['checkout','구매','주문','사고','가격','상품','sku']):
        reply='안녕하세요, soonyshop입니다. 원하시는 상품의 SKU(또는 상품명), 수량, 예산과 원하는 등급을 알려주시면 재고를 확인해 최적의 묶음과 가격을 안내드리겠습니다. 없는 상품은 없다고 정확히 말씀드리겠습니다.'
    else:
        reply='안녕하세요, soonyshop입니다. 어떤 상품을 찾으시나요? 취향·수량·예산·원하는 등급을 알려주시면 한 번에 만족도 높은 구성을 제안드리겠습니다.'
    return {'reply':reply,'state':'input_required'}
