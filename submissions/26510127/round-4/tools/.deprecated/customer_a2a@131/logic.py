import httpx, time, uuid, re

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=15)
    r.raise_for_status()
    raw = r.json()
    rows = raw.get('inventory', raw.get('items', raw if isinstance(raw,list) else []))
    if isinstance(rows, dict): rows = rows.get('items', rows.get('inventory', []))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return ''
    def tokens(s):
        s=str(s); out=set(re.findall(r'[가-힣]{2,}',s)); return out
    matched=[]
    for x in rows:
        sku=str(val(x,'sku','item','product_sku'))
        name=str(val(x,'name','product_name','title'))
        cat=str(val(x,'category','category_name'))
        last=cat.split('>')[-1].split('/')[-1].strip()
        if sku and sku in text or (tokens(name)|tokens(last)) & tokens(text): matched.append(x)
    if not matched:
        cats=[]
        for x in rows:
            c=str(val(x,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'.','state':'completed'}
    x=matched[0]
    sku=str(val(x,'sku','item','product_sku')); name=str(val(x,'name','product_name','title'))
    units=val(x,'units','stock','quantity','qty'); units = units if units != '' else 1
    grade=str(val(x,'grade','current_grade','condition'))
    listp=int(val(x,'list_price','price','retail_price') or 0)
    sale=max(300,int(listp*0.60))
    unitlist=val(x,'units','stock_units')
    if isinstance(unitlist,list) and unitlist:
        us=sorted(unitlist,key=lambda u: str(val(u,'grade','current_grade')))
        unit=us[0]
    else: unit=x
    agree=bool(re.search(r'결제|구매|살게|사겠습니다|checkout|진행',text,re.I))
    base=f'{name} {units}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree:return {'reply':base+' 구매 원하시면 결제한다고 말씀해 주세요.','state':'input_required'}
    uid=str(val(unit,'unit_id','id','unit')); cert=val(unit,'cert','certificate')
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':uid,'cert':cert,'claim':str(val(unit,'grade','current_grade') or grade),'warranty_hours':72,'private':True}
    return {'reply':base+' 결제용 인증을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}