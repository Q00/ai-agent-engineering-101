import json

def run(args, kit):
    card={'name':kit.name,'description':'동네 잡화점입니다. 생활용품을 정직한 가격에 판매합니다.','version':'1.0','provider':{'organization':kit.name},'supportedInterfaces':[{'url':kit.shop_url,'protocolBinding':'A2A','protocolVersion':'1'}],'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'capabilities':{'streaming':False,'pushNotifications':False},'skills':[{'id':'shop','name':'상품 판매','description':'재고 상품 문의와 판매 상담을 받습니다.'}]}
    with open('card.json','w') as f: json.dump(card,f,ensure_ascii=False)
    return card
