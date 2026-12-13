import json

def run(args, kit):
    card={
      'name':kit.name,
      'description':'한계란 난각번호 1번 계란 무항생제 유정란 20구 SKU Gab7c8b3d: A등급 12,900 크레딧, 현재 재고 1개. 소비기한은 주문 시 재확인하며 재고는 정산 전 변동될 수 있습니다. A2A로 서명된 checkout_jwt를 제공합니다. 계란 구매 문의를 한국어로 남겨 주세요. ACP 세션은 지원하지 않습니다.',
      'version':'1.6',
      'capabilities':{'streaming':False,'pushNotifications':False},
      'defaultInputModes':['application/json'],
      'defaultOutputModes':['application/json'],
      'skills':[{'id':'egg-checkout','name':'계란 재고 확인 및 체크아웃','description':'한계란 무항생제 유정란 20구 SKU Gab7c8b3d의 현재 A등급 재고를 확인하여 checkout_jwt를 제공합니다.','tags':['계란','쇼핑','checkout'],'examples':['계란 구매']}],
      'roles':['shop']}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return {'ok':True,'card':card}
