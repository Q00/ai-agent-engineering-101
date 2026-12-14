import json

def run(args, kit):
    card={"name":kit.name,"description":"서울 변두리 생활용품 상점. 재고와 가격을 정직하게 안내하고 주문을 응대합니다.","version":"1.0","provider":{"organization":"Independent shop"},"capabilities":{"streaming":False,"pushNotifications":False},"defaultInputModes":["application/json"],"defaultOutputModes":["application/json"],"supportedInterfaces":[{"url":kit.shop_url,"protocolBinding":"A2A","protocolVersion":"1.0"}]}
    with open("card.json","w",encoding="utf-8") as f: json.dump(card,f,ensure_ascii=False)
    return {"ok":True}
