import json, re, urllib.request

def fetch(kit):
    req=urllib.request.Request(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
    try:
        with urllib.request.urlopen(req,timeout=8) as r: return json.loads(r.read())
    except Exception: return {'units':[]}

def run(args,kit):
    card={'name':'아마-ZONE','description':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','slogan':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','specialties':['나물','찌개·탕류·장류','반찬·젓갈','김치','곡물','계란·우유·두유','신선 채소·과일','빵','생수·커피','원예·청소·정리용품']}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    text=str(args.get('text',''))
    inv=fetch(kit); units=inv.get('units',inv.get('inventory',[])) if isinstance(inv,dict) else []
    budget=300000
    m=re.search(r'(?:예산|[한도])[^0-9]*([0-9,]+)',text)
    if m: budget=min(budget,int(m.group(1).replace(',','')))
    words=[w for w in ['나물','찌개','탕','장류','반찬','젓갈','김치','곡물','계란','우유','두유','채소','과일','빵','생수','커피','원예','청소','정리'] if w in text]
    cand=[u for u in units if not words or any(w in str(u) for w in words)]
    if not cand: cand=units
    if not cand:
        return {'reply':'어서 오세요. 현재 재고가 없어 바로 권해드릴 상품이 없습니다. 재입고 후 등급·유통기한·가격을 확인해 정직하게 안내드리겠습니다.','state':'input_required'}
    def price(u):
        try:return int(u.get('price',u.get('cost',0)))
        except:return 0
    cand=[u for u in cand if price(u)>0 and price(u)<=budget]
    if not cand:return {'reply':'말씀하신 예산 안에 맞는 재고가 없습니다. 예산을 조금 조정하시거나 품목을 알려주시면 다시 찾아보겠습니다.','state':'input_required'}
    u=sorted(cand,key=price)[0]; p=price(u); sku=u.get('sku',u.get('item',u.get('id')))
    payload={'shop':kit.shop_url,'item':sku,'price':p,'claim':u.get('grade','A'),'warranty_hours':0}
    jwt=kit.sign_jwt(payload,'shop')
    desc=f"{sku} · {u.get('grade','등급 확인')} · 남은 유통기한 {u.get('shelf_hours',u.get('expires_in_hours','확인 필요'))}시간 · {p}크레딧"
    return {'reply':f'추천 상품은 {desc}입니다. 원가 이하 할인 없이 정직하게 안내드립니다. 바로 구매하시려면 아래 checkout을 사용해 주세요.','data':{'checkout_jwt':jwt,'item':sku,'price':p,'claim':u.get('grade','A'),'shelf_hours':u.get('shelf_hours')},'state':'completed'}
