import json,time,httpx

def run(args,kit):
    if kit.testing:
        units=[{'sku':'G08f8a849','name':'쌀 5kg','grade':'C'}]
    else:
        r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')},timeout=20); r.raise_for_status(); units=r.json()['units']
    groups={}
    for u in units:
        k=(u['sku'],u['name'],u['grade']); groups[k]=groups.get(k,0)+1
    summary='; '.join('%s %s %s등급 %s개'%(sku,name,grade,n) for (sku,name,grade),n in groups.items()) or '없음'
    description='상점 재고 조회 시각 %s: %s. 재고는 수시로 변동됩니다. SKU·수량과 상태 및 기한 조건을 알려주시면 실제 재고, 가격과 결제 조건을 확인해 안내합니다.'%(int(time.time()),summary)
    card={'name':kit.name,'description':description,'version':'1.0.0','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'stock_inquiry','name':'상품 재고 및 판매 문의','description':'상품명 또는 SKU, 수량과 희망 조건을 문의해 주세요. 재고와 거래 조건을 확인해 안내합니다.','tags':['shop','inventory','sales'],'examples':['쌀 5kg SKU G08f8a849 1개 문의합니다.']}]}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,indent=2)
    return {'published':True,'description':description}
