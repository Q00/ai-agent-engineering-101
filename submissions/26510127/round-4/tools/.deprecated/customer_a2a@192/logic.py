import httpx,time,re,uuid

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    inv=r.json()
    units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    def words(x):
        return set(re.findall(r'[가-힣]{2,}',str(x or '')))
    matches=[]
    for u in units:
        if int(u.get('qty',u.get('quantity',1)))<=0 or u.get('sold') or u.get('status') in ('sold','out'):
            continue
        sku=str(u.get('sku',u.get('item','')))
        name=str(u.get('name',u.get('product_name','')))
        cat=str(u.get('category',''))
        tail=cat.split('>')[-1].strip().split('/')[-1]
        if sku in text or words(name+' '+tail)&words(text):
            matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(u.get('category','')).split('>')[-1].strip()
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats), 'state':'completed'}
    def grade(u):
        return {'A':3,'B':2,'C':1}.get(str(u.get('grade',u.get('claim',''))).upper(),0)
    matches.sort(key=grade,reverse=True)
    u=matches[0]
    sku=str(u.get('sku',u.get('item','')))
    name=str(u.get('name',u.get('product_name',sku)))
    gradev=str(u.get('grade',u.get('claim','')))
    listp=int(u.get('list_price',u.get('price',u.get('list',0))))
    sale=max(300,int(listp*0.60))
    agree=any(x in text.lower() for x in ['구매','살게','결제','checkout','체크아웃','동의','주문'])
    reply=f'마감 정리 세일입니다! {name} {len(matches)}개, 현재 등급 {gradev}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree:
        return {'reply':reply+' 구매·결제를 원하시면 말씀해주세요.', 'state':'completed'}
    unit=str(u.get('unit_id',u.get('id',u.get('unit',''))))
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':u.get('cert',''),'claim':gradev,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 체크아웃을 전달합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}