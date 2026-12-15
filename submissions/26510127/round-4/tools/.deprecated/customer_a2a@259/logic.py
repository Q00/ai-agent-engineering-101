import httpx,re,time

def walk(x):
    if isinstance(x,dict):
        yield x
        for v in x.values(): yield from walk(v)
    elif isinstance(x,list):
        for v in x: yield from walk(v)

def get(d,ks,default=''):
    for k in ks:
        if isinstance(d,dict) and d.get(k) not in (None,''): return d[k]
    return default

def run(args,kit):
    text=str(args.get('text',''))
    raw=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    groups={}
    for d in walk(raw):
        if not isinstance(d,dict): continue
        sku=str(get(d,['sku','item','product_sku']))
        name=str(get(d,['product_name','name','title','product']))
        if sku: groups.setdefault(sku,[]).append(d)
        elif name: groups.setdefault(name,[d])
    tw=set(re.findall(r'[가-힣]{2,}',text)); found=[]
    for sku,us in groups.items():
        names=' '.join(str(get(u,['product_name','name','title','product'])) for u in us)
        cats=' '.join(str(get(u,['category','category_name'])) for u in us)
        if sku.lower() in text.lower() or tw & set(re.findall(r'[가-힣]{2,}',names+' '+cats)):
            found.append((sku,us,names.strip() or sku))
    if not found:
        cats=[]
        for us in groups.values():
            c=str(get(us[0],['category','category_name']))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'입니다.','state':'completed'}
    sku,us,name=found[0]
    grade=lambda u:str(get(u,['grade','condition','quality'],'미기재'))
    unit=sorted(us,key=lambda u:{'A+':0,'A':1,'새상품':0,'B':2,'C':3}.get(grade(u),2))[0]
    lp=int(float(get(unit,['list_price','msrp','retail_price','original_price','price'],1000) or 1000)); price=max(300,int(lp*.6)); floor=max(300,int(lp*.35))
    agree=bool(re.search(r'구매|살게|살께|결제|체크아웃|checkout|진행|동의|할게|주세요',text,re.I))
    nums=[int(x) for x in re.findall(r'(?<!\d)\d{3,}(?!\d)',text)]
    if agree and nums: price=max(floor,min(price,nums[-1]))
    reply=f'{name} {len(us)}개 보유, 등급 {grade(unit)}, 마감 정리 세일 가격 {price} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 나면 전액 환불합니다. (정가 {lp} credits 기준)'
    if not agree: return {'reply':reply+' 마감 세일로 진행할까요?','state':'input_required'}
    now=int(time.time()); payload={'id':f'{kit.name}-{now}-{sku}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':f'sale-{now}-{sku}','currency':'credits','iat':now,'unit':get(unit,['unit_id','unit','id'],sku),'cert':get(unit,['cert']), 'claim':grade(unit),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 서명을 전달합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}