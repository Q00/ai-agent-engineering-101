import time, re, uuid, httpx

def run(args, kit):
    text=str(args.get('text',''))
    h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20)
    r.raise_for_status(); inv=r.json()
    units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    if isinstance(units,dict):
        units=[dict(v,sku=k) if isinstance(v,dict) else {'sku':k,'units':v} for k,v in units.items()]
    def words(x):
        return set(re.findall(r'[가-힣]{2,}',str(x)))
    matches=[]
    for x in units:
        sku=str(x.get('sku',x.get('item','')))
        name=str(x.get('name',x.get('product_name',x.get('product',''))))
        cat=str(x.get('category',x.get('category_name',''))).split('/')[-1]
        hay=words(name)|words(cat)
        if sku and sku in text or hay & words(text): matches.append(x)
    if not matches:
        cats=[]
        for x in units:
            c=str(x.get('category',x.get('category_name','')))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats), 'state':'completed'}
    x=matches[0]
    sku=str(x.get('sku',x.get('item',''))); name=str(x.get('name',x.get('product_name',x.get('product',sku))))
    us=x.get('units',x.get('stock',x.get('quantity',1)))
    if isinstance(us,dict): us=[us]
    if not isinstance(us,list): us=[{'id':x.get('unit_id',''), 'grade':x.get('grade',''), 'cert':x.get('cert')} for _ in range(int(us))]
    us=[u for u in us if isinstance(u,dict)]
    grade_order={'A':0,'새상품':0,'S':0,'B':1,'C':2}
    us.sort(key=lambda u:grade_order.get(str(u.get('grade',u.get('claim',''))),9))
    u=us[0] if us else x
    listp=int(x.get('list_price',x.get('price',x.get('list',0))))
    sale=max(300,int(listp*0.60))
    low=max(300,int(listp*0.35))
    agree=bool(re.search(r'구매|살게|결제|checkout|체크아웃|사겠습니다|네',text,re.I))
    g=str(u.get('grade',u.get('claim',x.get('grade',''))))
    base=f'{name} {len(us)}개 보유, 현재 등급 {g}, 마감 정리 세일 가격 {sale} credits (정가 {listp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.'
    if not agree: return {'reply':base+' 구매·결제를 원하시면 말씀해 주세요.', 'state':'completed'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u.get('id',u.get('unit_id')),'cert':u.get('cert') if u.get('cert') is not None else None,'claim':g,'warranty_hours':72,'private':True}
    return {'reply':base+' checkout_jwt를 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}