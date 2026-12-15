import httpx, time, uuid, re

def run(args, kit):
    msg = str(args.get('text','')).strip()
    h = {'authorization':'Bearer '+kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=h, timeout=20)
    r.raise_for_status()
    raw = r.json()
    inv = raw.get('inventory', raw) if isinstance(raw, dict) else raw
    if isinstance(inv, dict): inv = inv.get('items', inv.get('units', []))
    units = inv if isinstance(inv, list) else []
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None: return x[k]
        return None
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    agree = any(x in msg.lower() for x in ['결제','구매','checkout','살게','사겠습니다','동의','진행'])
    matches=[]
    for u in units:
        sku=val(u,'sku','item','product_sku')
        name=val(u,'product_name','name','product') or ''
        cat=val(u,'category','category_name') or ''
        grade=val(u,'grade','claim','condition') or '미상'
        textwords=words(name)|words(str(cat).split('/')[-1])|words(str(cat).split('>')[-1])
        if (sku and str(sku) in msg) or (textwords & words(msg)):
            matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=val(u,'category','category_name')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(map(str,cats)) if cats else '없음')+'.','state':'completed'}
    bysku={}
    for u in matches: bysku.setdefault(str(val(u,'sku','item','product_sku')),[]).append(u)
    sku, arr = next(iter(bysku.items()))
    def rank(u):
        g=str(val(u,'grade','claim','condition') or '')
        return {'A':0,'새상품':0,'S':0,'B':1,'C':2}.get(g,9)
    unit=sorted(arr,key=rank)[0]
    name=val(unit,'product_name','name','product') or sku
    grade=val(unit,'grade','claim','condition') or '미상'
    lp=val(unit,'list_price','price','listPrice')
    try: lp=int(lp)
    except: lp=0
    sale=max(300,(lp*60)//100)
    qty=sum(1 for u in units if str(val(u,'sku','item','product_sku'))==sku)
    reply=f'마감 정리 세일입니다! {name} {qty}개 보유, 현재 등급 {grade}, 정가 {lp} credits 기준 마감가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if agree:
        p={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':'sale-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':val(unit,'unit_id','id','unit'),'cert':val(unit,'cert') if val(unit,'cert') is not None else None,'claim':grade,'warranty_hours':72,'private':True}
        p={k:v for k,v in p.items() if not (k=='cert' and v is None)}
        return {'reply':reply+' 결제 진행용 정보입니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
    return {'reply':reply,'state':'input_required'}
