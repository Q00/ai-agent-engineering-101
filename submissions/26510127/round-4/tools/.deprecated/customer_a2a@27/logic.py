import httpx, time, re, uuid

def _items(obj):
    if isinstance(obj,list): return obj
    if isinstance(obj,dict):
        for k in ('inventory','items','units','stock'):
            if isinstance(obj.get(k),list): return obj[k]
    return []

def _v(x,*ks,default=None):
    if not isinstance(x,dict): return default
    for k in ks:
        if k in x and x[k] is not None: return x[k]
    return default

def run(args, kit):
    text=str(args.get('text') or '')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    inv=_items(r.json())
    matches=[]
    for u in inv:
        sku=str(_v(u,'sku','item','product_sku',default=''))
        name=str(_v(u,'product_name','name','title',default=''))
        cat=str(_v(u,'category','category_name',default=''))
        last=cat.split('/')[-1].split('>')[-1].strip()
        words=set(re.findall(r'[가-힣]{2,}',name+' '+last))
        if sku and sku in text or any(w in text for w in words): matches.append(u)
    if not matches:
        cats=[]
        for u in inv:
            c=str(_v(u,'category','category_name',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'찾으시는 상품이 없습니다. 현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    u0=matches[0]
    sku=str(_v(u0,'sku','item','product_sku'))
    same=[u for u in inv if str(_v(u,'sku','item','product_sku'))==sku]
    grades={'new':4,'A':3,'B':2,'C':1}
    same.sort(key=lambda u:grades.get(str(_v(u,'grade','claim',default='')).lower(),grades.get(str(_v(u,'grade','claim',default='')),0)),reverse=True)
    unit=same[0]
    name=str(_v(unit,'product_name','name','title',default=sku))
    grade=str(_v(unit,'grade','claim',default='미확인'))
    lp=int(_v(unit,'list_price','price','listPrice',default=0))
    price=max(300,(lp*60)//100)
    reply=f'{name} {len(same)}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    agree=bool(re.search(r'결제|checkout|구매할게|살게|동의|진행|주문',text,re.I))
    if not agree: return {'reply':reply}
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':_v(unit,'unit','unit_id','id'),'cert':_v(unit,'cert',default=None),'claim':grade,'warranty_hours':72,'private':True}
    if payload['cert'] is None: del payload['cert']
    return {'reply':reply+' 결제용 checkout을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}