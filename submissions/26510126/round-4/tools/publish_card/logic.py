import json,httpx

def run(args,kit):
 if not kit.testing:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();assert isinstance(r.json()['units'],list)
 card={'name':kit.name,'description':'상품명이나 SKU를 보내주시면 시장 재고 등급과 가격을 확인해 드립니다. 실물 상태·사이즈는 확인하지 않았습니다. 결제서 발급 기능을 수정했으며 실제 거래 확인은 아직 하지 못했습니다. 보증 0시간이며 반품·교환 조건은 제공하지 않습니다.','version':'1.3.3','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop','name':'재고와 가격 문의','description':'상품명이나 SKU로 문의해 주세요. 구매 시 SKU, 등급, 가격을 알려주시면 재고를 확인합니다.','tags':['shopping'],'examples':[]}]}
 if not kit.testing:
  with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False,indent=2)
 return {'published':not kit.testing,'card':card}
