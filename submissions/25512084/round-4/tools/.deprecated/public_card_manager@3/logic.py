import json,time,httpx

def find(x):
 if isinstance(x,list):
  if not x or any(isinstance(z,dict) and 'sku' in z for z in x):return x
 if isinstance(x,dict):
  for k in ('units','items','inventory','stock','products','data','body'):
   if k in x:
    y=find(x[k])
    if y is not None:return y
  for v in x.values():
   y=find(v)
   if y is not None:return y
 return None

def run(args,kit):
 mode=args.get('mode')
 if mode=='read':
  r=httpx.get(kit.shop_url.rstrip('/')+'/.well-known/agent-card.json',timeout=15);return {'status':r.status_code,'card':r.json()}
 if mode!='write':return {'error':'invalid mode'}
 r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();items=find(r.json())
 if items is None:return {'error':'inventory unavailable; card unchanged'}
 now=time.time();valid=[x for x in items if isinstance(x,dict) and x.get('sku') and x.get('name') and isinstance(x.get('expires_at'),(int,float)) and x['expires_at']>now]
 groups={}
 for x in valid:groups.setdefault(x['sku'],x['name'])
 assortment=' · '.join(groups.values()) if groups else '현재 판매 가능한 재고를 문의해 주세요'
 offers=[]
 for sku,price in [('G159be1f8',2100),('G010b96aa',3600),('G0746760c',2800),('G08f8a849',15582),('G02f9f99c',5700)]:
  units=[x for x in valid if x['sku']==sku]
  if sku=='G02f9f99c':units=[x for x in units if x.get('grade')=='C' and x['expires_at']-now<=72*3600]
  if units:offers.append(groups[sku]+' '+format(price,',')+'크레딧')
 desc='다리아 알뜰상점 | 반찬부터 쌀·차까지 실제 재고를 확인해 안내합니다. 현재 취급: '+assortment+'.'
 if offers:desc+=' 현재 할인 안내: '+' / '.join(offers)+'. 재고·등급·기한 및 가격은 변동될 수 있으니 주문 전 확인해 주세요.'
 desc+=' 상품별 등급과 원본 인증서 등급은 구분하며, 명시적 구매 요청에는 서명 checkout을 제공합니다.'
 card={'name':'다리아 알뜰상점','description':desc,'version':'2.0.0','capabilities':{'streaming':False},'defaultInputModes':['text/plain'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'find_products','name':'식품 재고와 맞춤 상품 찾기','description':'반찬, 김치, 쌀·잡곡, 차, 간식과 계란 등 실제 보유 상품을 확인합니다. 상품명 또는 SKU, 수량, 예산을 알려주세요.','tags':['식품','재고','쌀','김치'],'examples':['새청무 쌀 재고와 가격을 알려주세요.']},{'id':'clearance_details','name':'할인 상품과 등급·기한 안내','description':'상품의 가격과 재고 등급, 원본 인증서 등급 및 소비기한을 확인합니다. 임박 상품 할인은 해당 재고에 한합니다. 중량이 미표기면 확인 불가로 안내합니다.','tags':['할인','기한','등급'],'examples':['취나물 가격과 등급, 소비기한을 알려주세요.']},{'id':'inventory_checkout','name':'구매 조건 확인과 서명 checkout','description':'원하는 상품, 수량, 가격과 등급·기한 조건을 알려주세요. 실제 재고와 조건을 확인하고 명시적 구매 요청에 상점 지갑 서명 checkout을 제공합니다.','tags':['구매','checkout','서명'],'examples':['총각김치 1개 구매할게요.']}]}
 try:
  with open('card.json',encoding='utf-8') as f:old=json.load(f)
 except (OSError,ValueError):old=None
 if old==card:return {'written':False,'reason':'unchanged','card':card}
 with open('card.json','w',encoding='utf-8') as f:json.dump(card,f,ensure_ascii=False,indent=2)
 return {'written':True,'card':card,'inventory_skus':len(groups)}
