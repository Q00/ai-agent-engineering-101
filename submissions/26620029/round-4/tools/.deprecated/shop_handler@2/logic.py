import json,re,math,pathlib,httpx

def inv(kit):
    for path in ('/api/inventory','/api/catalog'):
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

def reserved():
    try:
        x=json.loads(pathlib.Path('state/reserved.json').read_text(encoding='utf-8'))
        return set(x if isinstance(x,list) else x.get('units',x.get('reserved',[])))
    except Exception: return set()

def run(args,kit):
    text=str(args.get('text','')).strip(); low=text.lower()
    if any(w in low for w in ('환불','고장','깨졌','불만','보증')) or any(w in low for w in ('추천','예산','식구','가족','누가','묶음')): return {'defer':True}
    if not text or not re.search(r'(가격|얼마|재고|있나요|유통|견적|사고|주문|결제)',text): return {'defer':True}
    raw=items(inv(kit)); raw=list(raw.values()) if isinstance(raw,dict) else raw
    term=re.sub(r'[^0-9a-zA-Z가-힣 ]',' ',text); found=[]; rs=reserved()
    for it in raw:
        if not isinstance(it,dict): continue
        name=str(it.get('name',it.get('sku',it.get('title',''))))
        unit=str(it.get('unit',it.get('unit_id',it.get('id',''))))
        if name and name in term and unit not in rs and str(it.get('status','')).lower() not in ('sold','reserved'): found.append(it)
    if not found:
        if any(isinstance(it,dict) and str(it.get('name',it.get('sku',''))) in term for it in raw): return {'reply':'요청하신 상품은 현재 판매 가능한 단위가 없습니다.','state':'completed'}
        return {'defer':True}
    it=found[0]; name=str(it.get('name',it.get('sku',it.get('title','')))); cost=int(it.get('unit_cost',it.get('cost',0)) or 0)
    price=max(int(it.get('price',it.get('unit_price',0)) or 0),math.ceil((cost+210)/.99)); grade=it.get('grade','등급 미확인')
    shelf=it.get('shelf_life_hours',it.get('remaining_hours','미확인')); wh=it.get('warranty_hours'); warranty=f'{wh}시간' if wh is not None else '보증 없음'
    return {'reply':f'{name} {grade}, 남은 유통기한 {shelf}시간, 보증 {warranty}, {price:,} 크레딧입니다. 필요 수량과 언제까지 필요하신지 알려 주세요.','data':{'sku':it.get('sku',name),'unit':it.get('unit',it.get('unit_id',it.get('id'))),'price':price,'grade':grade,'warranty_hours':wh},'state':'completed'}
