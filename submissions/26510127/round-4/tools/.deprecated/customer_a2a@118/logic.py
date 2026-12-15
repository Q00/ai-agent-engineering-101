import time, uuid, re, httpx

def run(args, kit):
    text = str(args.get('text') or '')
    tok = kit.token('shop')
    headers = {'authorization': 'Bearer ' + tok}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    inv = body.get('inventory', body)
    if isinstance(inv, dict):
        rows = inv.get('items', inv.get('inventory', []))
    else:
        rows = inv
    if not isinstance(rows, list): rows = []
    def val(x, *ks, default=None):
        for k in ks:
            if isinstance(x, dict) and x.get(k) is not None: return x[k]
        return default
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    asked = words(text)
    matches=[]
    for row in rows:
        sku=str(val(row,'sku','item','product_sku',default=''))
        name=str(val(row,'product_name','name','title',default=''))
        cat=str(val(row,'category','category_name',default=''))
        lastcat=cat.split('>')[-1].split('/')[-1].strip()
        if sku and sku in text or (asked & (words(name) | words(lastcat))):
            matches.append(row)
    if not matches:
        cats=[]
        for row in rows:
            c=str(val(row,'category','category_name',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음'), 'state':'completed'}
    row=matches[0]
    sku=str(val(row,'sku','item','product_sku'))
    name=str(val(row,'product_name','name','title',default=sku))
    units=val(row,'units','stock','quantity','qty',default=0)
    if isinstance(units,list): unitlist=units
    else: unitlist=[]
    count=len(unitlist) if unitlist else int(units or 0)
    grade=str(val(row,'grade','current_grade','claim',default=''))
    lp=int(val(row,'list_price','price','msrp',default=0) or 0)
    sale=max(300, int(lp*0.60))
    unit=None
    if unitlist:
        def rank(u):
            g=str(val(u,'grade','current_grade',default='')).lower()
            return {'new':0,'a':1,'a+':0,'b':2,'c':3}.get(g,1)
        unit=sorted(unitlist,key=rank)[0]
    else:
        unit=val(row,'unit',default={}) or {}
    agreed=bool(re.search(r'(구매|살게|살게요|결제|checkout|체크아웃|동의|진행)', text, re.I))
    reply=f'마감 정리 세일입니다. {name} {count}개, 현재 등급 {grade}, 세일가 {sale}크레딧입니다(정가 {lp}크레딧). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if agreed and count>0:
        uid=str(val(unit,'unit_id','id','unit',default=''))
        cert=val(unit,'cert',default=None)
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':uid,'cert':cert,'claim':str(val(unit,'grade','current_grade',default=grade)),'warranty_hours':72,'private':True}
        jwt=kit.sign_jwt(payload,'shop')
        return {'reply':reply+' 결제용 checkout을 준비했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}
    return {'reply':reply,'state':'input_required'}
