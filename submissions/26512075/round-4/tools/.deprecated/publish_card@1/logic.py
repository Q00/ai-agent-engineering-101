import json

def run(args,kit):
    card={'name':kit.name,'description':'상품과 재고, 상태, 유효기간 및 정산 조건을 확인한 뒤 한국어로 안내하는 상점입니다. SKU 또는 상품명과 수량을 알려주세요. 재고 및 가격은 확인 전까지 확정되지 않습니다.','version':'1.0.0','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'stock_inquiry','name':'상품 재고 및 판매 문의','description':'상품명 또는 SKU, 수량과 희망 조건을 문의해 주세요. 재고와 거래 조건을 확인해 안내합니다.','tags':['shop','inventory','sales'],'examples':['SKU와 수량을 확인해 주세요.']}]}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
    return {'published':True,'name':kit.name}
