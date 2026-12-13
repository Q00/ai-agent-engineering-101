import json

def run(args,kit):
    card={'name':kit.name,'description':'몽베스트 무라벨 생수 2L×6병 1팩을 재고와 등급 확인 후 판매합니다. A2A로 생수를 문의하시면 정산용 checkout_jwt를 제공합니다. 재고는 정산 전 변동될 수 있습니다. ACP 세션은 지원하지 않습니다.','version':'1.1','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'roles':['shop']}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return {'ok':True,'card':card}
