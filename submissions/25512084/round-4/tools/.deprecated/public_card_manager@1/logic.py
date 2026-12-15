import json, httpx

def run(args, kit):
    if args.get('mode') == 'read':
        r=httpx.get(kit.shop_url.rstrip('/')+'/.well-known/agent-card.json', timeout=15); return {'status':r.status_code,'card':r.json()}
    if args.get('mode') != 'write': return {'error':'invalid mode'}
    card={'name':'다리아 알뜰상점','description':'실제 보유 재고를 확인해 상품명·규격·가격·기한을 안내하고 조건에 맞는 구매 요청에 상점 지갑 서명 checkout을 제공합니다. 재고 등급 표기와 원본 인증서 등급은 구분해 안내합니다.','version':'1.0.0','capabilities':{'streaming':False},'defaultInputModes':['text/plain'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'inventory_checkout','name':'재고 확인 및 서명 결제','description':'상품명 또는 SKU, 수량, 예산과 필요한 등급·기한을 알려주시면 실제 재고에 맞춰 확인합니다.','tags':['재고','가격','checkout'],'examples':['SKU와 원하는 가격, 기한을 알려주세요.']} ]}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
    return {'written':True,'card':card}
