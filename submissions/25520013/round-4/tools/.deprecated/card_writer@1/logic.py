import json, os, time

def run(args, kit):
    def load(p, default):
        try:
            with open(p, encoding='utf-8') as f: return json.load(f)
        except FileNotFoundError: return default
    stock=load('data/stock.json',{})
    prices=load('data/prices.json',{})
    catalog=load('data/catalog.json',{})
    units=stock.get('units', stock if isinstance(stock,list) else [])
    if isinstance(units,dict): units=list(units.values())
    cats=catalog.get('items',catalog.get('catalog',catalog)) if isinstance(catalog,dict) else catalog
    cmap={x.get('sku'):x for x in cats if isinstance(x,dict)}
    order=['Gab7c8b3d','G0746760c','G08f8a849','G159be1f8','G02f9f99c','G6e208aec','G5e1cf31d','G3c4127d8','G0467ce40','G2b27288a','G00b8acf0','Ge7c7a1f6']
    grouped={}
    for u in units:
        sku=u.get('sku')
        if sku in prices: grouped.setdefault(sku,[]).append(u)
    def pick(sku):
        return sorted(grouped[sku],key=lambda u:({'A':0,'B':1,'C':2}.get(u.get('grade'),9),prices.get(u.get('unit'),{}).get('price',10**18)))[0]
    skus=[s for s in order if s in grouped]
    skus += [s for s in grouped if s not in skus and (cmap.get(s,{}).get('kind','goods')=='goods')]
    skus=skus[:8]
    now=int(time.time()); parts=[]; products=[]
    for sku in skus:
        u=pick(sku); c=cmap.get(sku,{})
        name=u.get('name',c.get('name',sku)); short=' '.join(name.replace('[',' ').replace(']',' ').split()[:3])
        price=prices[u['unit']]['price']; exp=u.get('expires_at')
        hours=round((exp-now)/3600) if exp else None
        parts.append(f"{short} {u.get('grade','')} {price}원")
        products.append({'name':name,'sku':sku,'grade':u.get('grade'),'price':price,'hours_left':hours})
    desc='[lee-sungsoo] 지금 재고: '+ ' · '.join(parts) + ' — 말씀하시면 바로 결제서 드려요(결제는 buy에 가게 이름 lee-sungsoo만). 등급·기한 있는 그대로, 24시간 보증.'
    card={'name':'lee-sungsoo','description':desc,'skills':[{'id':'buy','name':'말씀만 하세요','description':'필요한 물건을 말씀하시면 등급, 남은 기한, 가격과 바로 살 수 있는 결제서를 함께 드립니다.','tags':['생필품','식품','장보기'],'examples':['쌀 5kg 있어요?','크리넥스 주세요','집들이 선물 추천해 주세요']}],'products':products}
    with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False,separators=(',',':'))
    return {'ok':True,'count':len(products)}
