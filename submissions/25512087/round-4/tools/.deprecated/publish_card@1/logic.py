import json
def run(args,kit):
 card={'name':kit.name,'description':'박리다매 할인마트. USB-C 전원 젠더, 주방 걸이, 생수, 과자, 카라멜, 귀리 판매. SKU를 보내시면 실시간 재고, 등급·인증서·남은 기한, 정가 대비 할인율과 서명된 결제서를 즉시 드립니다.','version':'1.0.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop_checkout','name':'인증 상품 즉시 견적','description':'상품 SKU를 보내면 실제 재고의 인증서와 등급, 기한 및 할인 가격과 서명된 체크아웃 제공','tags':['shop','checkout','discount'],'examples':['G012bf967','G0026722f','G00b8acf0'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
 with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
 return {'published':True,'skus':['G012bf967','G0026722f','G010b96aa','G00a44d3b','G006670f7','G00b8acf0']}
