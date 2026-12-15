import base64, re, time, uuid, httpx

def _ko_words(s):
    return set(re.findall(r'[가-힣]{2,}', s or ''))

def _items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','units','stock','data'):
            if isinstance(obj.get(k), list): return obj[k]
        if isinstance(obj.get('data'), dict): return _items(obj['data'])
    return []

def _get(it,*keys,default=None):
    for k in keys:
        if isinstance(it,dict) and k in it and it[k] is not None: return it[k]
    return default

def _grade_rank(g):
    return {'A+':5,'A':4,'B+':3,'B':2,'C':1}.get(str(g).upper(),0)

def run(args, kit):
    text = str(args.get('text',''))
    headers={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=20)
    r.raise_for_status()
    inv=r.json(); items=_items(inv)
    asked=_ko_words(text)
    matches=[]
    for it in items:
        sku=str(_get(it,'sku','item','product_sku',default=''))
        name=str(_get(it,'name','product_name','title',default=''))
        cat=str(_get(it,'category','category_name',default=''))
        tail=cat.split('>')[-1].split('/')[-1].strip()
        words={sku} | _ko_words(name) | _ko_words(tail)
        if (sku and sku in text) or asked.intersection(words): matches.append(it)
    if not matches:
        cats=[]
        for it in items:
            c=str(_get(it,'category','category_name',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    bysku={}
    for it in matches:
        sku=str(_get(it,'sku','item','product_sku',default=''))
        bysku.setdefault(sku,[]).append(it)
    chosen_sku=next(iter(bysku)); group=bysku[chosen_sku]
    group.sort(key=lambda x:_grade_rank(_get(x,'grade','claim','condition',default='')),reverse=True)
    it=group[0]
    name=str(_get(it,'name','product_name','title',default=chosen_sku))
    grade=str(_get(it,'grade','claim','condition',default=''))
    list_price=int(_get(it,'list_price','price','msrp',default=0))
    sale=max(300,(list_price*60)//100)
    qty=len(group)
    agree=bool(re.search(r'(구매|살게|결제|체크아웃|checkout|동의|진행)',text,re.I))
    base=f'마감 정리 세일입니다! {name} {qty}개 보유, 현재 등급 {grade}, 정가 {list_price} credits 기준 closing-sale 가격 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    if not agree:
        return {'reply':base+' 구매·체크아웃을 원하시면 말씀해 주세요.'}
    unit=str(_get(it,'unit','unit_id','id',default=''))
    cert=_get(it,'cert',default=None)
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':chosen_sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':base+' 체크아웃 정보를 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
