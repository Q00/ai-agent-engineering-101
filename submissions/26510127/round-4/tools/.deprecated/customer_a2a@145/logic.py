import time,re,uuid

def run(args,kit):
    import httpx
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')},timeout=15)
    r.raise_for_status(); raw=r.json()
    inv=raw.get('inventory',raw) if isinstance(raw,dict) else raw
    units=[]
    def walk(x):
        if isinstance(x,list):
            for y in x: walk(y)
        elif isinstance(x,dict):
            if any(k in x for k in ('sku','item','unit_id','unitId')): units.append(x)
            else:
                for y in x.values(): walk(y)
    walk(inv)
    def val(u,*ks):
        for k in ks:
            if k in u and u[k] is not None:return u[k]
        return None
    def match(u):
        sku=str(val(u,'sku','item') or '')
        if sku and sku.lower() in text.lower(): return True
        name=str(val(u,'product_name','productName','name') or '')
        cat=str(val(u,'category') or '')
        last=re.split(r'[>/|,]',cat)[-1]
        return any(w in text for s in (name,last) for w in re.findall(r'[가-힣]{2,}',s))
    ms=[u for u in units if match(u)]
    if not ms:
        cats=[]
        for u in units:
            c=str(val(u,'category') or val(u,'product_name','productName','name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats),'state':'completed'}
    by={}
    for u in ms: by.setdefault(str(val(u,'sku','item')),[]).append(u)
    def rank(u): return {'A+':0,'A':1,'최상':2,'B':3,'중':4,'C':5}.get(str(val(u,'grade','claim') or ''),9)
    lines=[]; chosen=None
    for sku,us in by.items():
        us.sort(key=rank); u=us[0]
        if chosen is None: chosen=(sku,u)
        name=str(val(u,'product_name','productName','name') or sku); grade=str(val(u,'grade','claim') or '미정')
        lp=int(val(u,'list_price','listPrice','price') or 0); sale=max(300,int(lp*.6))
        lines.append(f'{name}({sku}) {len(us)}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits (정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.')
    out=' '.join(lines)
    if re.search(r'(구매|살게|사겠습니다|결제|checkout|체크아웃|주문)',text,re.I):
        sku,u=chosen; lp=int(val(u,'list_price','listPrice','price') or 0); price=max(300,int(lp*.6)); uid=str(val(u,'unit_id','unitId','id','unit') or '')
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':uid,'cert':val(u,'cert') if val(u,'cert') is not None else None,'claim':str(val(u,'grade','claim') or ''),'warranty_hours':72,'private':True}
        return {'reply':out,'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':out,'state':'completed'}
