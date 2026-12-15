import json

def run(args,kit):
    card={'name':kit.name,'description':'정직하게 재고와 가격을 안내하고 주문을 처리하는 동네 가게입니다.','url':kit.shop_url,'version':'4.0.0','skills':[{'id':'customer_reply','name':'고객 문의','description':'재고, 가격, 등급, 주문 문의에 답합니다.','a2a':True}]}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return card
