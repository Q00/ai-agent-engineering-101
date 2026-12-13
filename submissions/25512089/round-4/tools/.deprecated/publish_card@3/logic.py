import json

def run(args,kit):
    card={'name':kit.name,'description':'몽베스트 무라벨 생수 2L×6병 1팩(SKU G00b8acf0). 재고 확인 후 C등급 2,850, B등급 3,100 크레딧. 등급과 유통기한은 문의 시 확인합니다. A2A로 정산용 checkout_jwt 제공. 재고는 정산 전 변동될 수 있습니다. ACP 세션은 지원하지 않습니다.','version':'1.2','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'skills':[{'id':'water-checkout','name':'생수 재고 확인 및 체크아웃','description':'몽베스트 생수 SKU G00b8acf0의 재고와 등급을 확인하여 서명된 checkout_jwt를 제공합니다.','tags':['생수','쇼핑','checkout'],'examples':['몽베스트 생수 C등급 구매','생수 B등급 있나요?']}],'roles':['shop']}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return {'ok':True,'card':card}
