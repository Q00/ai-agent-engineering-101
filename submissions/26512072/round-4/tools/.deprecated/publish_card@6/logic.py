import json

def run(args,kit):
 desc='TrueGrade Market(bjeon01): 쌀 5kg·햅쌀 5kg·쌀 2kg·둥굴레차·휴지·커피를 시장 가운데 값보다 약 7% 싸게 팝니다. 여러 개를 말씀하시면 하나씩, 다음이라고 하시면 이어서 결제서를 드립니다. 등급과 남은 기한은 그대로 말씀드립니다. 상품별 가격과 재고는 문의해 주세요.'
 card={'name':kit.name,'description':desc,'url':kit.shop_url,'version':'4.3.0','skills':[{'id':'customer_reply','name':'식품 재고·가격·주문','description':'쌀, 계란, 김치, 반찬, 채소의 재고와 가격, 등급, 기한 및 주문 안내','a2a':True}]}
 with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
 return card
