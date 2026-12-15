import json

def run(args,kit):
 card={'name':kit.name,'description':'TrueGrade Market(bjeon01): 계란, 총각김치, 취나물, 쌈채소, 두부 등 식품을 판매합니다. 재고와 유통기한은 문의 시 실시간 확인하며 등급과 가격을 정직하게 안내합니다.','url':kit.shop_url,'version':'4.1.0','skills':[{'id':'customer_reply','name':'식품 재고·가격·주문','description':'계란, 김치, 반찬, 채소, 두부 등의 실시간 재고와 가격, 등급, 유통기한 및 주문을 안내합니다.','a2a':True}]}
 with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
 return card
