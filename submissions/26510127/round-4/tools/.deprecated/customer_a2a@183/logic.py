import httpx, time, re, uuid

def _get(obj, *keys, default=None):
    if isinstance(obj, dict):
        for k in keys:
            if k in obj: return obj[k]
    return default

def _units(inv):
    if isinstance(inv, dict):
        for k in ('inventory','items','stock','units'):
            v=inv.get(k)
            if isinstance(v,list): return v
        if any(k in inv for k in ('sku','item','unit_id','unit')): return [inv]
    if isinstance(inv,list): return inv
    return []

def _words(s):
    return set(re.findall(r'[가-힣]{2,}', str(s or '')))

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=kit.testing and 5 or 20)
    inv=r.json()
    units=_units(inv)
    groups={}
    for u in units:
        if not isinstance(u,dict): continue
        sku=str(_get(u,'sku','item',default=''))
        if not sku: continue
        groups.setdefault(sku,[]).append(u)
    matches=[]
    for sku, us in groups.items():
        u0=us[0]
        name=str(_get(u0,'product_name','name','product',default=sku))
        cat=str(_get(u0,'category','category_name',default=''))
        last=cat.split('>')[-1].split('/')[-1].strip()
        terms={sku}|_words(name)|_words(last)
        if any(t and t in text for t in terms): matches.append((sku,us,name))
    if not matches:
        cats=[]
        for us in groups.values():
            c=str(_get(us[0],'category','category_name',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    agree=bool(re.search(r'(구매|살게|살게요|결제|checkout|체크아웃|주문|동의)',text,re.I))
    lines=[]
    for sku,us,name in matches:
        def rank(x):
            g=str(_get(x,'grade','claim',default='')).lower(); return {'a':0,'a+':0,'최상':0,'새상품':0,'new':0,'b':1,'중':1,'c':2}.get(g,1)
        u=sorted(us,key=rank)[0]
        grade=str(_get(u,'grade','claim',default='미상'))
        lp=int(_get(u,'list_price','price','listPrice',default=0) or 0)
        price=max(300,(lp*60)//100)
        lines.append(f'{name} / {len(us)}개 / {grade} / 마감 정리 세일 {price} credits (정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
        if agree:
            payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':_get(u,'unit_id','unit','id',default=''),'cert':_get(u,'cert',default=None),'claim':grade,'warranty_hours':72,'private':True}
            if payload['cert'] is None: payload.pop('cert')
            return {'reply':'\n'.join(lines),'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
    return {'reply':'\n'.join(lines)}
