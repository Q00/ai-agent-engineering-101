import json

def run(args,kit):
    products=[('water','생수','G00b8acf0','몽베스트 무라벨 생수 2L×6병 1팩','C등급 2,850, B등급 3,100'),('rice','쌀','G08f8a849','독도사랑 새청무 쌀 5kg','B등급 10,620'),('egg','계란','Gab7c8b3d','한계란 무항생제 유정란 20구','B등급 8,400'),('tea','둥굴레차','G0746760c','동서 둥굴레차 50T 60g','B등급 3,206')]
    desc=' '.join(f'{name} SKU {sku}: {price} 크레딧.' for _,_,sku,name,price in products)+' 재고, 등급과 소비기한은 주문 시 확인하며 재고는 정산 전 변동될 수 있습니다. A2A로 서명된 checkout_jwt를 제공합니다. 여러 상품은 각각 별도로 주문해 주세요. ACP 세션은 지원하지 않습니다.'
    skills=[{'id':id+'-checkout','name':short+' 재고 확인 및 체크아웃','description':name+' SKU '+sku+'의 재고와 등급을 확인하여 checkout_jwt를 제공합니다.','tags':[short,'쇼핑','checkout'],'examples':[short+' 구매']} for id,short,sku,name,price in products]
    card={'name':kit.name,'description':desc,'version':'1.5','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['application/json'],'defaultOutputModes':['application/json'],'skills':skills,'roles':['shop']}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    return {'ok':True,'card':card}
