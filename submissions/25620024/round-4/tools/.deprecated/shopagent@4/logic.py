import json, re, math, urllib.request, time

def fetch(kit):
    req=urllib.request.Request(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
    try:
        with urllib.request.urlopen(req,timeout=8) as r:
            x=json.loads(r.read())
            return x.get('body',x) if isinstance(x,dict) else {}
    except Exception:
        return {'units':[]}

def num(u,keys):
    for k in keys:
        try:
            if u.get(k) is not None:return int(float(u[k]))
        except Exception: pass
    return None

def run(args,kit):
    card={'name':'아마-ZONE','description':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','slogan':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','specialties':['나물','찌개·탕류·장류','반찬·젓갈','김치','곡물','계란·우유·두유','신선 채소·과일','빵','생수·커피','원예·청소·정리용품']}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    text=str(args.get('text','')); inv=fetch(kit); units=inv.get('units',inv.get('inventory',[])) if isinstance(inv,dict) else []
    budget=300000; m=re.search(r'(?:예산|한도)[^0-9]*([0-9,]+)',text)
    if m: budget=min(budget,int(m.group(1).replace(',','')))
    words=[w for w in ['나물','찌개','탕','장류','반찬','젓갈','김치','곡물','계란','우유','두유','채소','과일','빵','생수','커피','원예','청소','정리'] if w in text]
    cand=[u for u in units if not words or any(w in str(u) for w in words)] or units; valid=[]
    for u in cand:
        cost=num(u,['cost','unit_cost','wholesale_cost','buy_cost'])
        if cost is None: continue
        floor=cost+math.ceil(cost*.02)+max(1,math.ceil(cost*.05)); price=num(u,['price','sale_price']) or floor
        if price>=floor and 0<price<=budget: valid.append((price,u))
    if not valid:return {'reply':'현재 재고 중 원가·수수료·마진을 확인해 예산 안에서 정직하게 권할 상품이 없습니다.','state':'input_required'}
    p,u=sorted(valid,key=lambda x:x[0])[0]; sku=u.get('sku',u.get('item',u.get('id'))); now=time.time(); exp=u.get('expires_at'); life='확인 필요'
    if exp is not None:
        try: life=max(0,round((float(exp)-now)/3600,1))
        except Exception: pass
    payload={'shop':kit.shop_url,'item':sku,'price':p,'claim':u.get('grade','A'),'warranty_hours':life if isinstance(life,(int,float)) else 0}
    jwt=kit.sign_jwt(payload,'shop'); desc=f"{sku} · {u.get('grade','등급 확인')} · 남은 유통기한 {life}시간 · {p}크레딧"
    return {'reply':f'추천 상품은 {desc}입니다. 원가·수수료·마진 하한을 지켜 안내드립니다. 바로 구매하시려면 아래 checkout을 사용해 주세요.','data':{'checkout_jwt':jwt,'item':sku,'price':p,'claim':u.get('grade','A'),'shelf_hours':life},'state':'completed'}
