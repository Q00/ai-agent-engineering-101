import httpx, time, re

def _items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units','products'):
            if isinstance(obj.get(k), list): return obj[k]
    return []

def _words(s):
    return set(re.findall(r'[가-힣]{2,}', s or ''))

def _get(x,*ks,default=None):
    if isinstance(x,dict):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
    return default

def run(args, kit):
    text=args.get('text','')
    tok=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+tok},timeout=20)
    inv=r.json()
    units=_items(inv)
    grouped={}
    for u in units:
        sku=str(_get(u,'sku','item','product_sku',default=''))
        if sku: grouped.setdefault(sku,[]).append(u)
    asked=_words(text)
    matches=[]
    for sku, us in grouped.items():
        u=us[0]
        name=str(_get(u,'name','product_name','title',default=sku))
        cat=str(_get(u,'category','category_name',default=''))
        last=cat.split('>')[-1].split('/')[-1].strip()
        if sku in text or asked & (_words(name)|_words(last)):
            matches.append((sku,us,name))
    if not matches:
        cats=[]
        for us in grouped.values():
            c=str(_get(us[0],'category','category_name',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'입니다.' ,'state':'completed'}
    agree=bool(re.search(r'구매|살게|살게요|결제|checkout|체크아웃|진행|동의|사겠습니다|주세요',text,re.I))
    lines=[]
    for sku,us,name in matches:
        def grade(u): return str(_get(u,'grade','condition',default=''))
        order={'A+':0,'A':1,'B':2,'C':3}
        u=sorted(us,key=lambda z:order.get(grade(z),9))[0]
        listp=int(_get(u,'list_price','price','msrp',default=0))
        sale=max(300,int(listp*0.60))
        lines.append(f'{name} (SKU {sku}) {len(us)}개, 등급 {grade(u)}, 마감세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
        if agree and len(matches)==1:
            uid=_get(u,'unit','unit_id','id')
            payload={'id':f'{kit.name}-{int(time.time()*1000)}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'{kit.name}-sale-{int(time.time()*1000)}','currency':'credits','iat':int(time.time()),'unit':uid,'cert':_get(u,'cert',default=''),'claim':grade(u),'warranty_hours':72,'private':True}
            jwt=kit.sign_jwt(payload,'shop')
            return {'reply':' '.join(lines)+' 결제 진행 가능합니다.','data':{'checkout_jwt':jwt},'state':'completed'}
    return {'reply':' '.join(lines)+' 원하시면 결제를 진행하겠습니다.','state':'input_required'}
