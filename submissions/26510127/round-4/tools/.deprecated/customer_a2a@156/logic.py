import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    low = text.lower()
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    r.raise_for_status()
    body = r.json()
    rows = body.get('inventory', body if isinstance(body, list) else body.get('items', []))
    if isinstance(rows, dict): rows = rows.get('items', [])
    def val(x,*ks,default=None):
        for k in ks:
            if isinstance(x,dict) and k in x: return x[k]
        return default
    def toks(x):
        s = str(x or '')
        return set(re.findall(r'[가-힣]{2,}', s))
    matches=[]
    for x in rows:
        sku=val(x,'sku','item','product_sku')
        name=val(x,'name','product_name','title',default='')
        cat=val(x,'category','category_name',default='')
        words=toks(name)|toks(str(cat).split('/')[-1])|toks(str(cat).split('>')[-1])
        if (sku and str(sku).lower() in low) or any(w in text for w in words): matches.append(x)
    if not matches:
        cats=[]
        for x in rows:
            c=str(val(x,'category','category_name',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 재고 카테고리: '+(' · '.join(cats) if cats else '없음')+'입니다.' ,'state':'completed'}
    x=matches[0]
    sku=val(x,'sku','item','product_sku')
    units=val(x,'units','stock','inventory',default=[])
    if isinstance(units,int): units=[]
    if not units and val(x,'unit_id','unit') is not None: units=[x]
    def grade(u): return str(val(u,'grade','claim','condition',default=''))
    rank={'new':0,'A':0,'a':0,'B':1,'b':1,'C':2,'c':2}
    unit=sorted(units,key=lambda u:rank.get(grade(u),9))[0] if units else x
    count=len(units) if units else int(val(x,'quantity','qty','count',default=0) or 0)
    name=val(x,'name','product_name','title',default=sku)
    gradev=grade(unit) or str(val(x,'grade','claim',default=''))
    listed=int(val(x,'list_price','price','msrp',default=0) or 0)
    sale=max(300, int(listed*0.60))
    reply=f'마감 정리 세일입니다! {name} {count}개, 현재 등급 {gradev}, 마감세일가 {sale} credits입니다(정가 {listed} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=any(k in text for k in ['구매','살게','결제','checkout','체크아웃','주문','사겠습니다','살까요'])
    if not agree: return {'reply':reply,'state':'input_required'}
    uid=val(unit,'unit_id','id','unit')
    cert=val(unit,'cert',default=None)
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':uid,'cert':cert,'claim':gradev,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 체크아웃을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}