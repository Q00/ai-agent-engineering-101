import json

def run(args, kit):
    try:
        with open('card.json', encoding='utf-8') as f:
            old=json.load(f)
            if not isinstance(old,dict): old={}
    except Exception:
        old={}
    products=old.get('products')
    catalog=old.get('catalog')
    card=dict(old)
    card.update({
        'name':kit.name,
        'description':'합리적인 가격과 실제 재고를 바탕으로 거래하는 상점입니다. 필요한 상품 SKU, 수량, 희망 가격을 한국어 또는 구조화 데이터로 알려 주세요. 재고와 원가를 확인한 뒤 정직하게 제안합니다.',
        'version':'1.0.0',
        'capabilities':{'streaming':False,'pushNotifications':False},
        'defaultInputModes':['text/plain','application/json'],
        'defaultOutputModes':['text/plain','application/json'],
        'skills':[{'id':'sales','name':'상품 문의 및 구매','description':'요청 SKU와 가격을 검토하여 재고와 가격을 안내합니다.','tags':['shop','sale'],'examples':['SKU와 희망 가격을 알려주세요.']}]
    })
    if isinstance(products,list): card['products']=products
    if isinstance(catalog,list): card['catalog']=catalog
    with open('card.json','w',encoding='utf-8') as f:
        json.dump(card,f,ensure_ascii=False,indent=2)
    return {'published':True,'card':card,'product_count':len(products) if isinstance(products,list) else len(catalog) if isinstance(catalog,list) else 0}
