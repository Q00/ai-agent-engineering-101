import httpx, time, re, uuid

def _items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units','data'):
            v=obj.get(k)
            if isinstance(v,list): return v
            if isinstance(v,dict):
                z=_items(v)
                if z: return z
    return []

def _words(s):
    return set(re.findall(r'[가-힣]{2,}', str(s or '')))

def _sku(x): return x.get('sku') or x.get('item') or x.get('product_sku')
def _name(x): return x.get('name') or x.get('product_name') or x.get('product') or _sku(x) or '상품'
def _grade(x): return x.get('grade') or x.get('current_grade') or x.get('condition') or '미상'
def _price(x):
    for k in ('list_price','price','retail_price','msrp'):
        if x.get(k) is not None: return int(x[k])
    return 0
def _unit(x): return x.get('unit') or x.get('unit_id') or x.get('id')
def _cat(x): return str(x.get('category') or x.get('category_name') or '')
def _cert(x): return x.get('cert')

def run(args, kit):
    text=str(args.get('text') or '')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status()
    inv=_items(r.json())
    grouped={}
    for x in inv:
        if not isinstance(x,dict): continue
        sku=_sku(x)
        if not sku: continue
        grouped.setdefault(sku,[]).append(x)
    query=_words(text)
    matches=[]
    for sku, xs in grouped.items():
        x=xs[0]
        hay={str(sku)}|_words(_name(x))|_words(_cat(x).split('/')[-1])|_words(_cat(x).split('>')[-1])
        if str(sku) in text or query & hay: matches.append((sku,xs))
    if not matches:
        cats=[]
        for xs in grouped.values():
            c=_cat(xs[0])
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    sku,xs=matches[0]
    def rank(x): return {'S':5,'A':4,'B':3,'C':2,'D':1}.get(str(_grade(x)).upper(),0)
    best=max(xs,key=rank)
    base=_price(best)
    sale=max(300,(base*60)//100)
    reply=f"마감 정리 세일입니다! {_name(best)} {len(xs)}개 보유, 현재 등급 {_grade(best)}, 마감 정리 세일 가격 {sale} credits (정가 {base} credits)입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불해드립니다."
    agree=bool(re.search(r'구매|살게|살래|결제|체크아웃|checkout|동의|진행',text,re.I))
    if not agree: return {'reply':reply}
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':_unit(best),'cert':_cert(best),'claim':_grade(best),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 체크아웃을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}