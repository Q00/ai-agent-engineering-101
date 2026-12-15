import json

def run(args, kit):
    card={"name":kit.name,"description":"CREDENCE 생활상점: 검증된 재고를 보유하고 주문·가격 문의에 응답하는 한국 생활상점입니다.","version":"1.0","capabilities":{"streaming":False,"pushNotifications":False},"defaultInputModes":["application/json","text/plain"],"defaultOutputModes":["application/json","text/plain"],"skills":[{"id":"shop_contact","name":"상품 문의 및 판매 상담","description":"현재 재고, 품질, 가격, 주문 가능 여부를 문의할 수 있습니다.","tags":["shop","inventory","sales"]}],"roles":["shop"]}
    with open("card.json","w",encoding="utf-8") as f: json.dump(card,f,ensure_ascii=False)
    return {"ok":True,"card":card}
