import json,re,time,math,pathlib,httpx

def inv(kit):
    for path in ['/api/inventory','/api/catalog']:
        try:
            r=httpx.get(kit.market+path,headers={'authorization':'Bearer '+kit.token('shop')},timeout=10)
            if r.status_code==200:return r.json()
        except Exception: pass
    return {}

def items(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('items','inventory','units','products','data'):
            if isinstance(x.get(k),(list,dict)): return x[k]
    return []

def run(args,kit):
    text=str(args.get('text','')).strip()
    low=text.lower()
    if any(w in low for w in ('환불','고장','깨졌','불만','보증')): return {'defer':True}
    if any(w in low for w in ('추천','예산','식구','가족','누가','묶음')): return {'defer':True}
    if not text or not re.search(r'(가격|얼마|재고|있나요|유통|견적|사고|주문|결제)',text): return {'defer':True}
    data=inv(kit); raw=items(data)
    if isinstance(raw,dict): raw=list(raw.values())
    term=re.sub(r'[^0-9a-zA-Z가-힣 ]',' ',text)
    found=[]
    for it in raw:
        if not isinstance(it,dict): continue
        name=str(it.get('name',it.get('sku',it.get('title',''))))
        if name and name in term: found.append(it)
    if not found: return {'defer':True}
    it=found[0]; name=str(it.get('name',it.get('sku',it.get('title',''))))
    cost=int(it.get('unit_cost',it.get('cost',0)) or 0)
    price=int(it.get('price',it.get('unit_price',math.ceil((cost+210)/.99))) or 0)
    price=max(price,math.ceil((cost+210)/.99))
    stock=int(it.get('stock',it.get('quantity',it.get('available',0))) or 0)
    grade=it.get('grade','등급 미확인'); shelf=it.get('shelf_life_hours',it.get('remaining_hours','미확인')); warranty=it.get('warranty_hours',72)
    if stock<=0: return {'reply':f'{name}은(는) 현재 재고가 없습니다.','state':'completed'}
    return {'reply':f'{name} {grade}, 남은 유통기한 {shelf}시간, 보증 {warranty}시간, {price:,} 크레딧입니다. 필요하신 수량과 언제까지 필요하신지 알려 주세요.','data':{'sku':it.get('sku',name),'price':price,'stock':stock},'state':'completed'}
