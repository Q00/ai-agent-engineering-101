import json

def run(args,kit):
 if args.get('setup'):
  card={'name':'kingsssik 골목상점','description':'2026년 햅쌀 씻어나온쌀 5kg 취급. 재고별 등급과 기한, 가격을 문의해 주세요. 재고는 변동됩니다. 다른 상품도 말씀해 주시면 찾아보겠습니다.','version':'1.0.0','skills':[{'id':'inquiry','name':'상품 문의 및 주문','description':'상품명 또는 SKU로 재고와 가격을 문의하고 결제서를 요청하세요.','tags':['shop','쌀','식품'],'examples':['씻어나온쌀 있나요?'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}], 'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'capabilities':{'streaming':False,'pushNotifications':False}}
  with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
  return {'ok':True}
 return {'defer':True}