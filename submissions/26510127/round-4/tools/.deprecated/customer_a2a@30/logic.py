import time,re,uuid,httpx

def units(x):
    if isinstance(x,list):
        o=[]
        for v in x:o+=units(v)
        return o
    if isinstance(x,dict):
        if 'sku' in x:return [x]
        for k in ('inventory','items','stock','units'):
            if k in x:return units(x[k])
        o=[]
        for v in x.values():o+=units(v)
        return o
    return []

def s(x):return '' if x is None else str(x)
def words(x):return set(re.findall(r'[가-힣]{2,}',x))
def run(args,kit):
    text=s(args.get('text'))
    r=httpx.get(kit.market.rstrip('/')+'/api/inventory',timeout=15);r.raise_for_status()
    us=units(r.json());ms=[]
    for u in us:
        sku=s(u.get('sku') or u.get('item') or u.get('id'));name=s(u.get('name') or u.get('product_name') or u.get('product') or u.get('title'));cat=s(u.get('category') or u.get('cat'));last=cat.split('/')[-1].split('>')[-1].strip()
        if (sku and sku.lower() in text.lower()) or any(w in text for w in words(name+' '+last)):ms.append(u)
    if not ms:
        cs=[]
        for u in us:
            c=s(u.get('category') or u.get('cat') or '기타')
            if c not in cs:cs.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cs),'state':'completed'}
    u=ms[0];sku=s(u.get('sku') or u.get('item') or u.get('id'));name=s(u.get('name') or u.get('product_name') or u.get('product') or u.get('title') or sku);grade=s(u.get('grade') or u.get('condition') or '미기재');unit=s(u.get('unit') or u.get('unit_id') or u.get('id'));lp=int(u.get('list_price') or u.get('price') or u.get('listPrice') or 0);sale=max(300,int(lp*.6));qty=sum(1 for x in us if s(x.get('sku') or x.get('item') or x.get('id'))==sku);base=f'{name} {qty}개 보유, 현재 등급 {grade}, 정가 {lp} credits 기준 마감 정리 세일가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'(살게|구매|결제|checkout|체크아웃|동의|진행|주세요|할게)',text,re.I):return {'reply':base+' 구매 원하시면 결제 진행해 드리겠습니다.','state':'completed'}
    price=sale;ns=re.findall(r'\d[\d,]*',text)
    if ns:
        p=int(ns[-1].replace(',',''))
        if max(300,int(lp*.35))<=p<=sale:price=p
    c=next(x for x in us if s(x.get('sku') or x.get('item') or x.get('id'))==sku)
    p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit,'cert':c.get('cert') if c.get('cert') is not None else None,'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':base+f' {price} credits로 결제 정보를 보냅니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}