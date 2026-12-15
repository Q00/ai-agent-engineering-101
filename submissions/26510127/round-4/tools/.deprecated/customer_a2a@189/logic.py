import httpx,time,uuid,re

def walk(x):
    if isinstance(x,dict):
        yield x
        for v in x.values(): yield from walk(v)
    elif isinstance(x,list):
        for v in x: yield from walk(v)

def run(args,kit):
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    raw=r.json(); us=[]
    for d in walk(raw):
        sku=d.get('sku') or d.get('SKU'); uid=d.get('unit') or d.get('unit_id') or d.get('id')
        if isinstance(uid,dict): uid=uid.get('id')
        if sku and uid is not None:
            us.append({'sku':str(sku),'unit':uid,'name':d.get('product_name') or d.get('name') or d.get('product') or '','category':d.get('category') or '','grade':d.get('grade') or d.get('current_grade') or d.get('condition') or '','list':d.get('list_price') or d.get('price') or d.get('msrp') or d.get('retail_price') or 0,'cert':d.get('cert')})
    text=args.get('text',''); matched=[]
    for u in us:
        words=re.findall(r'[가-힣]{2,}',u['name']+' '+str(u['category']).split('/')[-1])
        if u['sku'] in text or any(w in text for w in words): matched.append(u)
    if not matched:
        cats=[]
        for u in us:
            c=u['category'] or u['name'] or '상품'
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats or ['없음'])}
    matched.sort(key=lambda u:{'A':0,'B':1,'C':2}.get(str(u['grade']).upper(),9))
    groups={}
    for u in matched: groups.setdefault(u['sku'],[]).append(u)
    lines=[]
    for sku,arr in groups.items():
        u=arr[0]; lp=int(u['list']); sale=max(300,lp*60//100); floor=max(300,lp*35//100)
        lines.append(f"{u['name'] or sku}: {len(arr)}개, 현재 등급 {u['grade']}, 마감 정리 세일 {sale} credits (정가 {lp}, 최저 협의 {floor}). 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.")
    if not re.search(r'(구매|살게|결제|checkout|체크아웃|진행|동의|주문)',text,re.I): return {'reply':'\n'.join(lines)}
    u=matched[0]; price=max(300,int(u['list'])*60//100)
    p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u['cert'] if u['cert'] is not None else None,'claim':u['grade'],'warranty_hours':72,'private':True}
    return {'reply':'결제 진행 가능합니다. '+lines[0],'data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}