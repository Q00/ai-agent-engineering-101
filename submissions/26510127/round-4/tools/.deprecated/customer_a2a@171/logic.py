import httpx, time, re

def run(args, kit):
    text = str(args.get('text') or '')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer ' + kit.token('shop')}, timeout=20)
    inv = r.json()
    rows = inv.get('inventory', inv.get('items', inv if isinstance(inv, list) else []))
    if isinstance(rows, dict):
        rows = rows.get('units', rows.get('items', []))
    units=[]
    for x in rows:
        if not isinstance(x, dict): continue
        if x.get('status') in ('sold','broken','removed') or x.get('in_stock') is False: continue
        units.append(x)
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return ''
    matches=[]
    for u in units:
        sku=str(val(u,'sku','item','product_sku'))
        name=str(val(u,'product_name','name','product'))
        cat=str(val(u,'category','category_name'))
        toks=set(re.findall(r'[가-힣]{2,}', name+' '+cat))
        if sku and sku in text or any(t in text for t in toks): matches.append(u)
    agree=bool(re.search(r'(구매|살게|사겠습니다|결제|checkout|체크아웃|동의|진행)', text, re.I))
    if not matches:
        cats=[]
        for u in units:
            c=str(val(u,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 재고 카테고리: '+(', '.join(cats) if cats else '없음')+'.','state':'completed'}
    u=sorted(matches,key=lambda z: str(val(z,'grade','claim','condition')))[0]
    sku=str(val(u,'sku','item','product_sku'))
    name=str(val(u,'product_name','name','product'))
    grade=str(val(u,'grade','claim','condition'))
    try: listed=int(val(u,'list_price','price','listPrice'))
    except: listed=0
    sale=max(300, int(listed*0.60))
    qty=sum(1 for z in matches if str(val(z,'sku','item','product_sku'))==sku)
    base=f'{name}({sku}) {qty}개, 현재 등급 {grade}, 정가 {listed} credits 기준 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree: return {'reply':base+' 구매 원하시면 결제라고 말씀해주세요.','state':'completed'}
    unit_id=str(val(u,'unit','unit_id','id'))
    payload={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':unit_id,'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':base+' 결제 정보를 발급했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}