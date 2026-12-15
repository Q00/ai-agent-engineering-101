import time, uuid, re
import httpx

def _words(s):
    return set(re.findall(r'[가-힣]{2,}', s or ''))

def _units(inv):
    if isinstance(inv, dict):
        for k in ('inventory','items','stock','units'):
            if isinstance(inv.get(k), list): return inv[k]
        if isinstance(inv.get('data'), dict): return _units(inv['data'])
    return inv if isinstance(inv, list) else []

def _get(u, *keys, default=None):
    if not isinstance(u, dict): return default
    for k in keys:
        if k in u and u[k] is not None: return u[k]
    return default

def run(args, kit):
    text = args.get('text','')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    r.raise_for_status()
    raw = r.json()
    units = _units(raw)
    query = text.lower()
    grouped = {}
    for u in units:
        sku = _get(u,'sku','item','product_sku')
        if not sku: continue
        grouped.setdefault(str(sku), []).append(u)
    matches=[]
    qwords=_words(text)
    for sku, us in grouped.items():
        u=us[0]
        name=str(_get(u,'product_name','name','title',default=''))
        cat=str(_get(u,'category','category_name',default=''))
        tail=cat.split('>')[-1].split('/')[-1].strip()
        if sku.lower() in query or qwords.intersection(_words(name)) or qwords.intersection(_words(tail)):
            matches.append((sku,us,name,cat))
    if not matches:
        cats=[]
        for us in grouped.values():
            u=us[0]; c=str(_get(u,'category','category_name',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(' · '.join(cats) if cats else '없음')+'입니다.' ,'state':'completed'}
    sku, us, name, cat = matches[0]
    def grade(u): return str(_get(u,'grade','condition','quality',default=''))
    rank={'new':0,'a':1,'a+':0,'excellent':1,'b':2,'c':3}
    unit=sorted(us,key=lambda x:rank.get(grade(x).lower(),9))[0]
    list_price=int(_get(unit,'list_price','price','msrp',default=0) or 0)
    sale=max(300,(list_price*60)//100)
    low=max(300,(list_price*35)//100)
    g=grade(unit)
    agreement=any(x in text.lower() for x in ('결제','구매','살게','살게요','주문','체크아웃','동의','진행'))
    reply=f'{name} {len(us)}개 보유, 현재 등급 {g}, 마감 정리 세일 가격 {sale} credits입니다 (정가 {list_price} credits 기준). 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if agreement:
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':_get(unit,'unit','unit_id','id'),'cert':_get(unit,'cert',default=''),'claim':g,'warranty_hours':72,'private':True}
        jwt=kit.sign_jwt(payload,'shop')
        return {'reply':reply+' 결제용 checkout을 발급했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}
    return {'reply':reply,'state':'completed'}
