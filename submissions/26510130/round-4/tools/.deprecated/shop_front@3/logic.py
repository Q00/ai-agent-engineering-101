import json,time,uuid,httpx

def run(args,kit):
 if args.get('setup'):
  card={'name':'kingsssik 골목상점','description':'씻어나온 햅쌀 5kg 실재고 판매. 현재 재고와 등급·기한을 확인해 안내하며, 구매 요청 시 결제서를 드립니다. 상품값 7,000크레딧, 시장 수수료 별도. 재고는 변동됩니다.','version':'2.0.0','skills':[{'id':'order','name':'쌀 재고 문의 및 주문','description':'상품명이나 SKU G0467ce40으로 문의하세요. 구매 요청 시 재고가 있으면 checkout_jwt를 드립니다.','tags':['shop','쌀','식품'],'examples':['쌀 주문할게요'],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}], 'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'capabilities':{'streaming':False,'pushNotifications':False}}
  with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
  return {'ok':True}
 data=args.get('data') or {}
 if not isinstance(data,dict): data={}
 text=args.get('text') or ''
 sku=data.get('sku') or data.get('item')
 acceptable=data.get('acceptable')
 if (sku and sku!='G0467ce40') or (isinstance(acceptable,list) and 'G0467ce40' not in acceptable):
  return {'reply':'찾으시는 상품은 현재 확인된 재고에 없습니다. 씻어나온쌀 5kg은 재고를 확인해 드릴 수 있습니다.','state':'completed'}
 if not (sku or acceptable or any(x in text for x in ['쌀','재고','주문','구매','가격','살게','사겠','안녕'])):
  return {'defer':True}
 try:
  r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); inv=r.json()
  u=next((x for x in inv.get('units',[]) if x.get('sku')=='G0467ce40'),None)
  if not u: return {'reply':'죄송합니다. 씻어나온쌀은 현재 재고가 없습니다. 다음 입고 때 다시 확인해 주세요.','state':'completed'}
  price=7000
  msg='씻어나온 햅쌀 5kg, 현재 등급 %s, 소비기한 유닉스 시각 %s, 상품값 7,000크레딧입니다. 시장 결제 수수료는 별도입니다.'%(u.get('grade'),u.get('expires_at'))
  budget=data.get('budget')
  if isinstance(budget,(int,float)) and budget<price: return {'reply':msg+' 말씀하신 예산보다 상품값이 높습니다.','state':'completed'}
  task=str(uuid.uuid4()); base={'shop':kit.shop_url,'item':u['sku'],'price':price,'task':task}
  payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':task,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u['cert'],'warranty_hours':0}
  return {'reply':msg+' 결제서를 함께 드립니다. 판매 전까지 재고는 변동될 수 있습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'receipt':dict(base,sig_seller=kit.sign(base,'shop')),'sku':u['sku'],'price':price,'grade':u.get('grade'),'expires_at':u.get('expires_at')},'state':'completed'}
 except Exception:
  return {'reply':'지금 재고를 확인하지 못했습니다. 잠시 후 다시 문의해 주세요.','state':'completed'}