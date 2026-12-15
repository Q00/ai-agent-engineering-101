import httpx, time, re

def run(args, kit):
    text = str(args.get('text','')).strip()
    token = kit.token('shop')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+token}, timeout=30)
    r.raise_for_status()
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = [dict(v, sku=k) if isinstance(v,dict) else {'sku':k,'value':v} for k,v in units.items()]
    def words(x):
        return set(re.findall(r'[가-힣]{2,}', str(x)))
    matches=[]
    for u in units:
        sku=str(u.get('sku',u.get('item','')))
        name=str(u.get('name',u.get('product_name',u.get('product',''))))
        cat=str(u.get('category',''))
        last=cat.split('/')[-1].split('>')[-1]
        if sku and (sku in text or words(name)|words(last) & words(text)):
            matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(u.get('category','')).split('/')[-1].split('>')[-1]
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 판매 가능한 카테고리: '+', '.join(cats), 'state':'completed'}
    u=matches[0]
    sku=str(u.get('sku',u.get('item','')))
    same=[x for x in units if str(x.get('sku',x.get('item','')))==sku]
    def rank(x):
        return {'A':0,'새상품':0,'new':0,'B':1,'C':2}.get(str(x.get('grade',x.get('claim',''))),9)
    unit=sorted(same,key=rank)[0]
    name=str(unit.get('name',unit.get('product_name',unit.get('product',sku))))
    grade=str(unit.get('grade',unit.get('claim','')))
    list_price=int(unit.get('list_price',unit.get('price',0)))
    sale=max(300,(list_price*60)//100)
    agree=any(x in text.lower() for x in ['구매','살게','결제','checkout','주문','네'])
    reply=f'{name} {len(same)}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    if not agree: return {'reply':reply+' 구매 또는 결제를 말씀해 주세요.', 'state':'input_required'}
    payload={'id':f'{kit.name}-{sku}-{unit.get("unit_id",unit.get("id","u"))}-{int(time.time()*1000)}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'checkout-{kit.name}-{int(time.time()*1000)}','currency':'credits','iat':int(time.time()),'unit':unit.get('unit_id',unit.get('id')),'cert':unit.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}