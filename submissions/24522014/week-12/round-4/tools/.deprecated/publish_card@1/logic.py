import json

def run(args, kit):
    card={"name":kit.name,"description":"재고를 확인하고 합리적인 가격에 판매하는 동네 가게입니다.","version":"4.0.0","supportedInterfaces":[{"url":kit.shop_url,"protocolBinding":"A2A","protocolVersion":"1"}],"capabilities":{"streaming":False,"pushNotifications":False},"skills":[{"id":"inquiry","name":"재고·가격 문의","description":"SKU 또는 상품명으로 재고와 판매가를 문의합니다.","tags":["shop","inventory","sale"],"http":{"method":"A2A","url":kit.shop_url}}]}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return card
