import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=15)
    r.raise_for_status()
    raw = r.json()
    units = raw.get('inventory', raw.get('items', raw))
    if isinstance(units, dict):
        units = units.get('units', units.get('stock', []))
    if not isinstance(units, list): units = []
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None: return x[k]
        return None
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    matches=[]
    for u in units:
        sku=str(val(u,'sku','item','product_sku') or '')
        name=str(val(u,'product_name','name','title') or '')
        cat=str(val(u,'category','category_name') or '')
        hay=words(name) | words(cat.rsplit('>',1)[-1])
        if sku and sku in text or hay.intersection(words(text)):
            matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(val(u,'category','category_name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음')}
    bysku={}
    for u in matches:
        sku=str(val(u,'sku','item','product_sku') or '')
        bysku.setdefault(sku,[]).append(u)
    lines=[]
    checkout_ok=bool(re.search(r'동의|구매|결제|체크아웃|checkout|살게|사겠습니다|주문',text,re.I))
    data={}
    for sku, arr in bysku.items():
        arr.sort(key=lambda x: str(val(x,'grade','claim','condition') or ''))
        u=arr[0]
        name=str(val(u,'product_name','name','title') or sku)
        grade=str(val(u,'grade','claim','condition') or '미상')
        lp=val(u,'list_price','price','retail_price')
        try: price=max(300,int(float(lp)*0.60))
        except: price=300
        lines.append(f'{name} / {len(arr)}개 / 등급 {grade} / 마감 정리 세일 {price} credits (정가 {lp} credits)')
        if checkout_ok and len(bysku)==1:
            payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':val(u,'unit','unit_id','id'),'cert':val(u,'cert') if val(u,'cert') is not None else None,'claim':grade,'warranty_hours':72,'private':True}
            data={'checkout_jwt':kit.sign_jwt(payload,'shop')}
    reply='마감 정리 세일입니다! '+'; '.join(lines)+'\n새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매 당시 전액 환불해 드립니다.'
    return {'reply':reply, **({'data':data} if data else {})}