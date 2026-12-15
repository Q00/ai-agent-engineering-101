import httpx, time, uuid, re

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    r.raise_for_status()
    raw = r.json()
    inv = raw.get('inventory', raw.get('items', raw if isinstance(raw,list) else []))
    if isinstance(inv, dict):
        inv = inv.get('items', [])
    units=[]
    for x in inv:
        if not isinstance(x,dict): continue
        units.append(x)
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return ''
    def words(x):
        name=str(val(x,'product_name','name','product','title'))
        cat=str(val(x,'category','category_name'))
        tail=cat.split('>')[-1].split('/')[-1].strip()
        return set(re.findall(r'[가-힣]{2,}',name+' '+tail))
    qwords=set(re.findall(r'[가-힣A-Za-z0-9_-]{2,}',text))
    matched=[]
    for x in units:
        sku=str(val(x,'sku','item','product_sku'))
        if sku and sku in text or (words(x) & qwords): matched.append(x)
    if not matched:
        cats=[]
        for x in units:
            c=str(val(x,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'.','state':'completed'}
    x=matched[0]
    sku=str(val(x,'sku','item','product_sku'))
    same=[u for u in units if str(val(u,'sku','item','product_sku'))==sku]
    def rank(u):
        g=str(val(u,'grade','current_grade')).lower(); return {'new':5,'a':4,'b':3,'c':2}.get(g,1)
    same.sort(key=rank, reverse=True)
    unit=same[0]
    name=str(val(x,'product_name','name','product','title'))
    grade=str(val(unit,'grade','current_grade'))
    listp=int(val(x,'list_price','price','retail_price') or val(unit,'list_price','price','retail_price') or 0)
    sale=max(300, (listp*60)//100)
    qty=len(same)
    reply=f'마감 정리 세일입니다! {name} {qty}개 보유, 현재 등급 {grade}, 정가 {listp} credits 기준 마감 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=bool(re.search(r'구매|살게|결제|checkout|체크아웃|동의|진행',text,re.I))
    if not agree: return {'reply':reply,'state':'completed'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':val(unit,'unit_id','id','unit'),'cert':val(unit,'cert') if val(unit,'cert') else None,'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 전달합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
