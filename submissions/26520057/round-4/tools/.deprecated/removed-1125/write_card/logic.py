import json

def run(args, kit):
    card={'name':kit.name,'description':'동네에서 오래 장사한 생활용품·먹거리 가게입니다. 확인된 재고만 판매하며 등급·소비기한·가격을 정직하게 안내합니다. 한국어 문의에 빠르게 답합니다.','skills':[{'id':'shop','name':'상품 문의·판매','description':'상품명 또는 SKU, 용도, 수량, 예산을 말씀해 주세요. 재고·가격·등급·소비기한을 확인해 안내합니다.','tags':['생활용품','먹거리','한국어']}]}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
    return {'written':True,'card':card}
