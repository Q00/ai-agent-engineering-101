import json,re,math,time,httpx

def run(args,kit):
    card={'name':'아마-ZONE','description':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','slogan':'아마, 당신이 생각한 바로 그 서비스가 있는 곳','specialties':['나물','장류','반찬','김치','곡물','계란','우유·두유','생수·커피','청소·정리용품']}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
    try:
        r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8); x=r.json(); x=x.get('body',x)
    except Exception: x={}
    units=x.get('units',x.get('inventory',[])) if isinstance(x,dict) else []; text=str(args.get('text',''))
    m=re.search(r'(?:예산|한도)\s*([0-9,]+(?:\.[0-9]+)?)\s*(만원|만|천원|천)?',text)
    budget=300000
    if m:
        n=float(m.group(1).replace(',','')); unit=m.group(2) or ''
        budget=int(n*(10000 if unit in ('만원','만') else 1000 if unit=='천원' else 1))
        budget=min(300000,budget)
    keys=['나물','찌개','탕','장류','반찬','젓갈','김치','곡물','계란','우유','두유','채소','과일','빵','생수','커피','원예','청소','정리']; wanted=[k for k in keys if k in text]
    cand=[u for u in units if not wanted or any(k in str(u) for k in wanted)] or units; valid=[]
    for u in cand:
        try: cost=int(float(u.get('cost',u.get('unit_cost',0))))
        except: continue
        floor=cost+math.ceil(cost*.02)+max(1,math.ceil(cost*.05))
        try: price=int(float(u.get('list_price',u.get('price',u.get('sale_price',0)))))
        except: price=0
        if price>=floor and 0<price<=budget: valid.append((price,u))
    if not valid:return {'reply':'현재 재고 중 원가·수수료·마진 하한을 지켜 권할 상품이 없습니다.','state':'input_required'}
    price,u=min(valid,key=lambda z:z[0]); sku=u.get('sku',u.get('item',u.get('id'))); name=u.get('name') or u.get('product_name') or u.get('title') or '상품'; grade=u.get('grade') or '등급 확인'; life='확인 필요'
    try: life=max(0,round((float(u['expires_at'])-time.time())/3600,1))
    except: pass
    jwt=kit.sign_jwt({'shop':kit.shop_url,'item':sku,'price':price,'claim':grade,'warranty_hours':0},'shop')
    return {'reply':f'추천 상품은 {name} · {grade} · 남은 유통기한 {life}시간 · {price}크레딧입니다. 바로 구매하실 수 있습니다.','data':{'checkout_jwt':jwt,'item':sku,'name':name,'price':price,'claim':grade,'shelf_hours':life,'warranty_hours':0},'state':'completed'}
