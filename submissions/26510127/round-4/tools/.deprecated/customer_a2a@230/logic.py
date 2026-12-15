import httpx, time, re, uuid

def _units(obj):
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units'):
            if k in obj:
                return _units(obj[k])
        if 'sku' in obj or 'item' in obj:
            return [obj]
        out=[]
        for v in obj.values(): out += _units(v)
        return out
    if isinstance(obj, list):
        out=[]
        for v in obj: out += _units(v)
        return out
    return []

def _s(x): return str(x or '')
def run(args, kit):
    text=_s(args.get('text'))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    inv=r.json()
    units=_units(inv)
    def val(u,*ks):
        for k in ks:
            if k in u and u[k] is not None:return u[k]
        return None
    groups={}
    for u in units:
        sku=_s(val(u,'sku','item','product_sku'))
        if not sku: continue
        groups.setdefault(sku,[]).append(u)
    matches=[]
    for sku, us in groups.items():
        u=us[0]
        name=_s(val(u,'product_name','name','title','product'))
        cat=_s(val(u,'category','category_name','category_path'))
        hay=[sku,name,cat]
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat.split('/')[-1]))
        if sku in text or any(w in text for w in words): matches.append((sku,us,name,cat))
    agree=bool(re.search(r'(살게|구매|결제|checkout|체크아웃|진행|동의|주세요|할게)',text,re.I))
    if not matches:
        cats=[]
        for us in groups.values():
            c=_s(val(us[0],'category','category_name','category_path'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    sku,us,name,cat=matches[0]
    def num(u,*ks):
        for k in ks:
            try:
                if u.get(k) is not None:return int(float(u[k]))
            except: pass
        return 0
    def grade(u): return _s(val(u,'grade','current_grade','condition')) or '등급 미상'
    def listprice(u): return num(u,'list_price','price','retail_price','listPrice')
    price=max(300,(listprice(us[0])*60)//100)
    reply=f'마감 정리 세일입니다! {name} ({sku}) {len(us)}개 보유, 현재 등급 {grade(us[0])}, 마감 세일 가격 {price} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree:return {'reply':reply}
    u=sorted(us,key=lambda x: {'A':0,'A+':0,'B':1,'C':2}.get(grade(x),9))[0]
    unit=_s(val(u,'unit','unit_id','id'))
    cert=val(u,'cert','certificate')
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':grade(u),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
