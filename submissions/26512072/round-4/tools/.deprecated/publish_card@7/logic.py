import json

def run(args, kit):
 card={'name':kit.name,'description':'TrueGrade Market(bjeon01): 쌀 5kg·햅쌀 5kg·쌀 2kg·둥굴레차·휴지·키친타올 걸이·침대패드 등을 판매합니다. 등급과 남은 기한을 있는 그대로 안내합니다. 가격과 재고는 변동되므로 문의해 주세요. 여러 상품의 결제서는 하나씩 드리며 다음이라고 하시면 이어서 드립니다.','url':kit.shop_url,'version':'4.4.0','skills':[{'id':'customer_reply','name':'상품 재고·가격·주문','description':'식품과 생활용품의 재고, 가격, 등급, 기한 및 주문 안내','a2a':True}]}
 with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
 return card
