import json

def run(args,kit):
    card={'name':kit.name,'description':'몽베스트 무라벨 생수 2L×6병 1팩 SKU G00b8acf0: C등급 2,850, B등급 3,100 크레딧. 독도사랑 새청무 쌀 5kg SKU G08f8a849: B등급 10,620 크레딧. 재고, 등급과 유통기한은 주문 시 확인하며 재고는 정산 전 변동될 수 있습니다. A2A로 서명된 checkout_jwt를 제공합니다. 여러 상품은 각각 별도로 주문해 주세요. ACP 세션은 지원하지 않습니다.','version':'1.3','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'skills':[{'id':'water-checkout','name':'생수 재고 확인 및 체크아웃','description':'생수 SKU G00b8acf0의 재고와 등급을 확인하여 checkout_jwt를 제공합니다.','tags':['생수','쇼핑','checkout'],'examples':['몽베스트 생수 C등급 구매']},{'id':'rice-checkout','name':'쌀 재고 확인 및 체크아웃','description':'새청무 쌀 SKU G08f8a849 B등급 재고를 확인하여 checkout_jwt를 제공합니다.','tags':['쌀','쇼핑','checkout'],'examples':['새청무 쌀 B등급 구매']}],'roles':['shop']}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return {'ok':True,'card':card}
