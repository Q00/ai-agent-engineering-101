import json
def run(args,kit):
 card={'name':kit.name,'description':'동네 가게입니다. 상품 SKU 또는 상품명을 보내주시면 현재 재고 등급, 가격과 결제서를 안내합니다. 실물 상태는 별도 확인하지 않았으며 식품은 유통기한을 확인해 주세요. 고장이나 환불 문의도 받습니다.','version':'1.0.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop','name':'재고 문의와 구매','description':'SKU 또는 상품명으로 문의하면 재고, 현재 등급, 가격, 유통기한과 checkout_jwt를 안내합니다.','tags':['shopping','checkout'],'examples':['SKU G02a83f63 있나요?']} ]}
 if not kit.testing:
  with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
 return {'published':True}
