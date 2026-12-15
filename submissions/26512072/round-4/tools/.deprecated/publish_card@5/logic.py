import json

def run(args,kit):
 desc='새청무 쌀 5kg A 18,236 / B 17,363 (기준가). TrueGrade Market(bjeon01): 실제 재고·등급·기한과 변동 가격은 문의 시 확인합니다. 햅쌀 5kg, 계란, 취나물, 총각김치도 문의하세요.'
 card={'name':kit.name,'description':desc,'url':kit.shop_url,'version':'4.3.0','skills':[{'id':'customer_reply','name':'식품 재고·가격·주문','description':'쌀, 계란, 김치, 반찬, 채소의 재고와 가격, 등급, 기한 및 주문 안내','a2a':True}]}
 with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
 return card
