import httpx,time,uuid,re

def walk(x):
    if isinstance(x,dict):
        yield x
        for v in x.values(): yield from walk(v)
    elif isinstance(x,list):
        for v in x: yield from walk(v)

def words(s): return set(re.findall(r'[가-힣]{2,}|[A-Za-z0-9_-]{3,}',str(s or '')))

def run(args,kit):
    text=str(args.get('text',''))
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    rows=[]
    for o in walk(inv):
        if not isinstance(o,dict): continue
        sku=o.get('sku') or o.get('item') or o.get('product_sku')
        name=o.get('name') or o.get('product_name') or o.get('product')
        units=o.get('units') if isinstance(o.get('units'),list) else ([o] if o.get('unit_id') else [])
        price=o.get('list_price',o.get('price',o.get('msrp')))
        if sku and name and units and price is not None: rows.append((str(sku),str(name),str(o.get('category') or o.get('category_name') or ''),int(price),units))
    tokens=words(text); matches=[]
    for sku,name,cat,price,units in rows:
        tail=re.split(r'[/ >]',cat)[-1]
        if sku in text or ({sku}|words(name)|words(tail)) & tokens: matches.append((sku,name,cat,price,units))
    if not matches:
        cats=[]
        for _,name,cat,_,_ in rows:
            c=re.split(r'[/ >]',cat)[-1] or name
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats or ['없음']),'state':'completed'}
    sku,name,cat,list_price,units=matches[0]
    units=sorted(units,key=lambda u:0 if str(u.get('grade','')).lower() in ('new','a','a+') else 1)
    unit=units[0]; grade=str(unit.get('grade') or '미기재')
    sale=max(300,int(list_price*0.60)); minimum=max(300,int(list_price*0.35))
    msg=f'마감 정리 세일입니다! {name} {len(units)}개, 현재 등급 {grade}, 세일가 {sale} credits입니다. 정가 {list_price} credits 기준입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'구매|살게|결제|checkout|체크아웃|동의|주문',text,re.I): return {'reply':msg+' 구매 원하시면 말씀해 주세요.','state':'input_required'}
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit.get('id') or unit.get('unit_id'),'cert':unit.get('cert',unit.get('certificate')),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':msg+f' 결제용 checkout을 발급합니다. 최저 수락가는 {minimum} credits입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
