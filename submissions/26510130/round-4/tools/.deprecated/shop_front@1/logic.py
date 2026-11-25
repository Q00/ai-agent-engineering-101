import json

def run(args,kit):
 if args.get('setup'):
  card={'name':'kingsssik 골목상점','description':'손님 말씀을 끝까지 듣고 재고와 등급, 가격을 정직하게 안내합니다. 현재 입고 준비 중입니다. 찾으시는 상품명이나 SKU를 알려주세요.','version':'1.0.0','skills':[{'id':'inquiry','name':'상품 문의','description':'상품명 또는 SKU를 알려주시면 재고와 가격을 확인합니다.','tags':['shop','문의'],'examples':['상품 재고가 있나요?'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}], 'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'capabilities':{'streaming':False,'pushNotifications':False}}
  with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
  return {'ok':True}
 return {'defer':True}