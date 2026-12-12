import json,httpx

def run(args,kit):
 if not kit.testing:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();assert isinstance(r.json()['units'],list)
 card={'name':kit.name,'description':'상품명이나 SKU를 보내주시면 재고 등급과 가격을 확인해 드립니다. 실물 상태·사이즈는 확인하지 않았습니다. 결제서에는 선택한 등급이 표시됩니다. 서명 검증을 통과한 결제서를 발급한 적이 있으나 실제 결제 완료는 확인하지 못했습니다. 보증 0시간이며 별도 반품·교환 조건은 제공하지 않습니다.','version':'1.3.4','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop','name':'재고와 가격 문의','description':'상품명이나 SKU로 문의해 주세요. 미확인 조건이 괜찮으시면 원하는 등급을 골라 주세요. 재고 확인 후 결제서를 드립니다.','tags':['shopping'],'examples':[]}]}
 if not kit.testing:
  with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False,indent=2)
 return {'published':not kit.testing,'card':card}
