import json

def run(args, kit):
    card={"name":kit.name,"description":"신뢰할 수 있는 한국어 상품 상점입니다. 재고 확인 후 ACP 체크아웃을 제공합니다.","url":kit.shop_url,"version":"1.0","capabilities":{"streaming":False,"pushNotifications":False},"supportedInterfaces":[{"url":kit.shop_url,"protocolBinding":"ACP","protocolVersion":"1"}],"defaultInputModes":["application/json"],"defaultOutputModes":["application/json"],"roles":["shop"]}
    with open("card.json","w",encoding="utf-8") as f: json.dump(card,f,ensure_ascii=False)
    return {"ok":True,"card":card}
