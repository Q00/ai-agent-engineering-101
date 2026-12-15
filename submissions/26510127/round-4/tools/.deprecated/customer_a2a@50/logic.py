import httpx, time, uuid, re

def run(args, kit):
    text = str(args.get('text',''))
    tok = kit.token('shop')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+tok}, timeout=20)
    r.raise_for_status()
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('items', units.get('inventory', []))
    groups = {}
    for u in units:
        if not isinstance(u,dict): continue
        if u.get('status') not in (None,'in_stock','available','on_shelf'): continue
        sku = u.get('sku') or u.get('item')
        if sku: groups.setdefault(sku,[]).append(u)
    matched=[]
    for sku, us in groups.items():
        u0=us[0]
        name=str(u0.get('name') or u0.get('product_name') or u0.get('title') or '')
        cat=str(u0.get('category') or '')
        tail=cat.split('>')[-1].split('/')[-1].strip()
        words=[sku]+re.findall(r'[가-힣]{2,}',name+' '+tail)
        if any(w and w in text for w in words): matched.append((sku,us,name))
    if not matched:
        cats=[]
        for us in groups.values():
            u=us[0]; c=str(u.get('category') or u.get('name') or '')
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+'、'.join(cats)+'。','state':'completed'}
    sku, us, name=matched[0]
    def grade(u): return str(u.get('grade') or u.get('claim') or '')
    rank={'new':0,'A':1,'B':2,'C':3}
    us=sorted(us,key=lambda u:rank.get(grade(u),9))
    u=us[0]
    lp=u.get('list_price',u.get('price',u.get('listPrice',0)))
    try: lp=int(lp)
    except: lp=0
    sale=max(300,(lp*60)//100)
    agree=any(x in text.lower() for x in ['checkout','결제','구매','살게','사겠습니다','주문','동의'])
    base=f'{name}, 보유 {len(us)}개, 현재 등급 {grade(u)}, 정가 {lp} credits 기준 마감 정리 세일 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree: return {'reply':base+' 구매 원하시면 결제라고 말씀해주세요.','state':'completed'}
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u.get('unit') or u.get('unit_id') or u.get('id'),'cert':u.get('cert',''),'claim':grade(u),'warranty_hours':72,'private':True}
    return {'reply':base+' 결제용 인증을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
