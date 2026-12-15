import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text','')).strip()
    tok = kit.token('shop')
    h = {'authorization': 'Bearer '+tok}
    r = httpx.get(kit.market+'/api/inventory', headers=h, timeout=20)
    r.raise_for_status()
    body = r.json()
    rows = body.get('inventory', body if isinstance(body,list) else [])
    if isinstance(rows, dict): rows = rows.get('items', rows.get('inventory', []))
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return None
    def words(x):
        s = str(x or '')
        return set(re.findall(r'[가-힣]{2,}', s))
    matches=[]
    qwords=words(text)
    for x in rows:
        sku=str(val(x,'sku','item','id') or '')
        name=str(val(x,'product_name','name','product') or '')
        cat=str(val(x,'category','category_name') or '')
        tail=cat.split('>')[-1].split('/')[-1].strip()
        if sku and sku in text or qwords & (words(name)|words(tail)):
            matches.append(x)
    if not matches:
        cats=[]
        for x in rows:
            c=str(val(x,'category','category_name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'.'}
    x=matches[0]
    sku=str(val(x,'sku','item','id'))
    name=str(val(x,'product_name','name','product') or sku)
    units=x.get('units',[]) or []
    if not units and val(x,'unit_id','unit') is not None: units=[x]
    def grade(u): return str(val(u,'grade','claim') or '')
    rank={'new':4,'A':4,'a':4,'B':3,'b':3,'C':2,'c':2}
    unit=sorted(units,key=lambda u:rank.get(grade(u),1),reverse=True)[0] if units else x
    qty=len(units) if units else int(val(x,'quantity','qty','count') or 0)
    lp=int(val(x,'list_price','price','listPrice') or 0)
    sale=max(300, int(lp*0.60))
    low=max(300, int(lp*0.35))
    agree=bool(re.search(r'(구매|살게|살게요|결제|체크아웃|checkout|구입|동의)',text,re.I))
    common=f'{name} {qty}개, 현재 등급 {grade(unit)}, 마감 정리 세일 가격 {sale} credits입니다(정가 {lp} credits 기준). 새 상품이어도 내부 부품에 작은 불량 가능성이 있으며, 고장 시 결제 금액 전액 환불합니다.'
    if not agree: return {'reply':common+' 원하시면 결제 진행하겠습니다.'}
    price=sale
    m=re.search(r'(?:가격|price)\s*[:：]?\s*(\d+)',text,re.I)
    if m: price=max(low,min(sale,int(m.group(1))))
    uid=str(val(unit,'unit_id','unit','id') or '')
    cert=unit.get('cert') if isinstance(unit,dict) and 'cert' in unit else None
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':'close-'+uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':uid,'cert':cert,'claim':grade(unit),'warranty_hours':72,'private':True}
    payload={k:v for k,v in payload.items() if not (k=='cert' and v is None)}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':common+f' 결제용 체크아웃을 발급했습니다. 가격은 {price} credits입니다.','data':{'checkout_jwt':jwt},'state':'completed'}
