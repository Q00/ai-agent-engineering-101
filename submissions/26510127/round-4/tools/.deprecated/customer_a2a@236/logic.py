import time, json, re, uuid, httpx

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=15)
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('units', units.get('items', []))
    rows=[]
    for x in units:
        if not isinstance(x,dict): continue
        sku=x.get('sku') or x.get('item')
        if not sku: continue
        rows.append(x)
    def words(x):
        s=' '.join(str(x.get(k,'')) for k in ('name','product_name','product','category'))
        out=set(re.findall(r'[가-힣]{2,}',s))
        cat=str(x.get('category',''))
        tail=re.findall(r'[가-힣]{2,}',cat)
        if tail: out.add(tail[-1])
        return out
    matched=[]
    for x in rows:
        hay={str(x.get('sku',''))}|words(x)
        if any(w in text for w in hay if w): matched.append(x)
    if not matched:
        cats=[]
        for x in rows:
            c=str(x.get('category',''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' / '.join(cats), 'state':'completed'}
    x=matched[0]
    sku=str(x.get('sku') or x.get('item'))
    same=[u for u in rows if str(u.get('sku') or u.get('item'))==sku]
    def grade(u): return str(u.get('grade') or u.get('claim') or '미표기')
    rank={'new':0,'A':0,'최상':0,'B':1,'중고':1,'C':2,'하':2}
    unit=sorted(same,key=lambda u:rank.get(grade(u),9))[0]
    list_price=int(x.get('list_price') or x.get('price') or x.get('listPrice') or 0)
    price=max(300, int(list_price*0.60))
    name=str(x.get('name') or x.get('product_name') or x.get('product') or sku)
    reply=f'마감 정리 세일입니다. {name} {len(same)}개 보유, 현재 등급 {grade(unit)}, closing-sale 가격 {price} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다(정가 {list_price} credits). 구매/결제 진행할까요?'
    agree=bool(re.search(r'구매|결제|checkout|살게|주세요|동의|진행',text,re.I))
    if not agree: return {'reply':reply,'state':'completed'}
    cert=unit.get('cert')
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit.get('unit_id') or unit.get('unit') or unit.get('id'),'cert':cert,'claim':grade(unit),'warranty_hours':72,'private':True}
    if cert is None: payload['cert']=None
    return {'reply':reply+' 결제용 checkout_jwt를 전달합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
