import httpx, time, re, uuid

def _items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','units','stock'):
            if isinstance(obj.get(k), list): return obj[k]
    return []

def _get(x,*ks,default=None):
    if not isinstance(x,dict): return default
    for k in ks:
        if k in x and x[k] is not None: return x[k]
    return default

def _words(s):
    return set(re.findall(r'[가-힣]{2,}', str(s or '')))

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    inv=r.json()
    rows=_items(inv)
    groups={}
    for u in rows:
        sku=str(_get(u,'sku','item','product_sku',default=''))
        if not sku: continue
        groups.setdefault(sku,[]).append(u)
    matches=[]
    tw=_words(text)
    for sku, us in groups.items():
        u=us[0]
        name=str(_get(u,'product_name','name','title',default=sku))
        cat=str(_get(u,'category','category_name',default=''))
        last=cat.split('>')[-1].split('/')[-1].strip()
        if sku in text or tw & (_words(name)|_words(last)):
            matches.append((sku,us,name,cat))
    if not matches:
        cats=[]
        for us in groups.values():
            c=str(_get(us[0],'category','category_name',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    checkout=bool(re.search(r'(구매|살게|살게요|결제|체크아웃|주문|사고 싶|구입)',text))
    lines=[]
    chosen=None
    for sku,us,name,cat in matches:
        def rank(u):
            g=str(_get(u,'grade','condition',default='')).lower()
            return {'new':0,'a':1,'b':2,'c':3,'새상품':0,'신품':0}.get(g,1)
        unit=sorted(us,key=rank)[0]
        listp=int(_get(unit,'list_price','price','msrp',default=0) or 0)
        sale=max(300,(listp*60)//100)
        grade=str(_get(unit,'grade','condition',default='미상'))
        lines.append(f'{name} {len(us)}개, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits (정가 {listp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
        if chosen is None: chosen=(sku,us,unit,sale)
    out={'reply':' '.join(lines)}
    if checkout and chosen:
        sku,us,u,price=chosen
        uid=_get(u,'unit','unit_id','id')
        cert=_get(u,'cert',default=None)
        claim=_get(u,'grade','condition',default='')
        p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(price),'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':uid,'cert':cert,'claim':claim,'warranty_hours':72,'private':True}
        out['data']={'checkout_jwt':kit.sign_jwt(p,'shop')}
    return out
