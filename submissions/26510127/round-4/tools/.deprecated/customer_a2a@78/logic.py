import time, uuid, re, httpx

def run(args, kit):
    text = str(args.get('text',''))
    token = kit.token('shop')
    headers = {'authorization': 'Bearer '+token}
    r = httpx.get(kit.market+'/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    raw = r.json()
    rows = raw.get('inventory', raw.get('items', raw if isinstance(raw,list) else []))
    if isinstance(rows, dict): rows = rows.get('items', rows.get('inventory', []))
    units=[]
    for x in rows or []:
        if isinstance(x,dict):
            units.append(x)
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None:return x[k]
        return ''
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s)))
    matches=[]
    for u in units:
        sku=str(val(u,'sku','item','product_sku'))
        name=str(val(u,'product_name','name','product'))
        cat=str(val(u,'category','category_name'))
        last=cat.split('>')[-1].split('/')[-1].strip()
        if sku in text or words(name)|words(last) & words(text): matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(val(u,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats), 'state':'completed'}
    u0=matches[0]
    sku=str(val(u0,'sku','item','product_sku'))
    same=[u for u in units if str(val(u,'sku','item','product_sku'))==sku]
    grades={'A+':0,'A':1,'B':2,'C':3}
    same.sort(key=lambda u:grades.get(str(val(u,'grade','claim')),99))
    u=same[0]
    name=str(val(u,'product_name','name','product'))
    grade=str(val(u,'grade','claim','current_grade'))
    list_price=int(val(u,'list_price','price','listPrice') or 0)
    sale=max(300, int(list_price*0.60))
    lower=max(300, int(list_price*0.35))
    agree=bool(re.search(r'(결제|구매|살게|사겠습니다|checkout|체크아웃|주문)', text, re.I))
    if agree:
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':val(u,'unit','unit_id','id'),'cert':val(u,'cert'),'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':f'{name} {len(same)}개, {grade}등급, 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 결제 진행할게요!','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':f'{name} {len(same)}개 보유, 현재 {grade}등급, 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 원하시면 결제 도와드릴게요!','state':'completed'}