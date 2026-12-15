import re,time,uuid,httpx

def _list(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('inventory','items','stock','units','data'):
            if isinstance(x.get(k),(list,dict)): return _list(x[k])
    return []

def run(args,kit):
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    units=[u for u in _list(inv) if isinstance(u,dict) and not u.get('sold') and u.get('status') not in ('sold','판매됨')]
    text=str(args.get('text') or '')
    groups={}
    for u in units:
        sku=str(u.get('sku') or u.get('item') or u.get('product_sku') or '')
        if sku: groups.setdefault(sku,[]).append(u)
    hit=None
    for sku,us in groups.items():
        u=us[0]; name=str(u.get('name') or u.get('product_name') or u.get('productName') or '')
        cat=str(u.get('category') or u.get('category_name') or u.get('categoryName') or '')
        last=re.split(r'[/|,>ㆍ]',cat)[-1]
        terms=[sku]+re.findall(r'[가-힣]{2,}',name+' '+last)
        if any(t and t.lower() in text.lower() for t in terms): hit=(sku,us,name); break
    if not hit:
        cats=[]
        for us in groups.values():
            c=str(us[0].get('category') or us[0].get('category_name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음'),'state':'completed'}
    sku,us,name=hit; u=us[0]
    try: lp=int(u.get('list_price',u.get('listPrice',u.get('price',u.get('msrp',0)))))
    except: lp=0
    sale=max(300,lp*60//100)
    grade=str(u.get('grade') or u.get('condition') or '미기재')
    reply=f'마감 정리 세일입니다. {name} ({sku}) {len(us)}개 보유, 현재 등급 {grade}, 정가 {lp} credits 기준 세일가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 결제 전액을 환불합니다.'
    if not re.search(r'구매|살게|사고|결제|checkout|주문|진행',text,re.I): return {'reply':reply,'state':'completed'}
    best=sorted(us,key=lambda z:{'new':0,'A+':0,'A':0,'B':1,'C':2}.get(str(z.get('grade') or z.get('condition') or '').lower(),3))[0]
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':best.get('unit') or best.get('unit_id') or best.get('id'),'cert':best.get('cert'),'claim':best.get('grade') or best.get('condition'),'warranty_hours':72,'private':True}
    return {'reply':reply,'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
