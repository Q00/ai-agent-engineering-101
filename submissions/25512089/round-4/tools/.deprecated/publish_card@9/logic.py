import json

def run(args, kit):
    card={
      'name':kit.name,
      'description':'[본사공식] 몽베스트 무라벨 생수 2Lx6병(1팩) SKU G00b8acf0: B등급 5,400 크레딧, 현재 재고 1개. 소비기한 2026-12-21 11:08 KST까지. 주문 시 재고와 기한을 재확인하고 A2A로 서명된 checkout_jwt를 제공합니다. 생수 구매 문의를 한국어로 남겨 주세요.',
      'version':'2.0',
      'capabilities':{'streaming':False,'pushNotifications':False},
      'defaultInputModes':['application/json'],
      'defaultOutputModes':['application/json'],
      'skills':[{'id':'water-checkout','name':'생수 재고 확인 및 체크아웃','description':'SKU G00b8acf0 생수 B등급의 현재 재고와 소비기한을 확인하여 checkout_jwt를 제공합니다.','tags':['생수','물','checkout'],'examples':['생수 구매','G00b8acf0 구매']}],
      'roles':['shop']}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return {'ok':True,'card':card}
