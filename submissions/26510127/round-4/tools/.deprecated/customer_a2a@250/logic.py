import httpx, time, re, uuid

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status(); raw=r.json()
    units=raw.get('inventory',raw.get('items',raw if isinstance(raw,list) else []))
    if isinstance(units,dict): units=units.get('items',units.get('units',[]))
    def v(u,*ks):
        for k in ks:
            if u.get(k) is not None:return u[k]
        return ''
    groups={}
    for u in units:
        sku=str(v(u,'sku','item','product_sku'))
        if sku: groups.setdefault(sku,[]).append(u)
    def ws(s): return set(re.findall(r'[가-힣]{2,}',str(s)))
    matches=[]
    for sku,us in groups.items():
        u=us[0]; name=str(v(u,'name','product_name','title')); cat=str(v(u,'category','category_name'))
        if sku in text or ws(name)&ws(text) or ws(cat.split('>')[-1])&ws(text): matches.append((sku,us,name))
    if not matches:
        cats=[]
        for us in groups.values():
            c=str(v(us[0],'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats),'state':'completed'}
    sku,us,name=matches[0]
    rank={'new':0,'새상품':0,'A':0,'B':1,'C':2}
    us=sorted(us,key=lambda u:rank.get(str(v(u,'grade','condition','current_grade')),1)); u=us[0]
    grade=str(v(u,'grade','condition','current_grade')); lp=int(v(u,'list_price','price','msrp')); sale=max(300,lp*60//100)
    common=f'{name} {len(us)}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 정가 {lp} credits 기준입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 결제 금액 전액 환불합니다.'
    if not re.search(r'결제|구매|살게|살께|checkout|주문|사겠습니다|동의',text,re.I): return {'reply':common+' 구매 원하시면 말씀해 주세요.','state':'input_required'}
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':v(u,'unit','unit_id','id'),'cert':v(u,'cert','certificate'),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':common+' 결제 진행하겠습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}