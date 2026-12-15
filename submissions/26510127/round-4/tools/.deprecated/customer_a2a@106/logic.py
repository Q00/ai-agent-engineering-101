import json, re, time, uuid, httpx

def _items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units','data'):
            if k in obj:
                x=obj[k]
                if isinstance(x,list): return x
                if isinstance(x,dict): return _items(x)
    return []

def _get(x,*ks,default=None):
    if not isinstance(x,dict): return default
    for k in ks:
        if k in x and x[k] is not None: return x[k]
    return default

def _grade_rank(g):
    return {'new':5,'신품':5,'A':4,'a':4,'B':3,'b':3,'C':2,'c':2,'D':1,'d':1}.get(str(g),0)

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    raw=r.json()
    units=_items(raw)
    grouped={}
    for u in units:
        sku=str(_get(u,'sku','item','product_sku',default=''))
        if not sku: continue
        grouped.setdefault(sku,[]).append(u)
    matches=[]
    for sku, us in grouped.items():
        u0=us[0]
        name=str(_get(u0,'product_name','name','title',default=sku))
        cat=str(_get(u0,'category','category_name','kind',default=''))
        hay=name+' '+cat+' '+sku
        words=set(re.findall(r'[가-힣]{2,}',hay))
        if sku in text or any(w in text for w in words):
            matches.append((sku,us,name,cat))
    if not matches:
        cats=[]
        for us in grouped.values():
            c=str(_get(us[0],'category','category_name','kind',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' / '.join(cats), 'state':'completed'}
    wants_checkout=bool(re.search(r'(구매|살게|살게요|결제|체크아웃|checkout|동의|진행)',text,re.I))
    out=[]
    for sku,us,name,cat in matches:
        us=sorted(us,key=lambda u:_grade_rank(_get(u,'grade','condition','claim',default='')),reverse=True)
        u=us[0]
        grade=str(_get(u,'grade','condition','claim',default=''))
        list_price=int(_get(u,'list_price','price','msrp',default=0))
        sale=max(300,(list_price*60)//100)
        count=len(us)
        out.append((sku,us,name,grade,list_price,sale,u,count))
    if wants_checkout:
        sku,us,name,grade,list_price,sale,u,count=out[0]
        unit=str(_get(u,'unit','unit_id','id',default=''))
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':_get(u,'cert',default=''),'claim':grade,'warranty_hours':72,'private':True}
        jwt=kit.sign_jwt(payload,'shop')
        return {'reply':f'{name} {count}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 결제용 checkout을 발급했습니다.', 'data':{'checkout_jwt':jwt},'state':'completed'}
    lines=[]
    for sku,us,name,grade,list_price,sale,u,count in out:
        lines.append(f'{name} [{sku}] {count}개 / 등급 {grade} / 마감 정리 세일가 {sale} credits')
    return {'reply':'\n'.join(lines)+'\n새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.', 'state':'completed'}