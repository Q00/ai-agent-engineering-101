import httpx, time, re, uuid

def b64parts(s):
    return s

def run(args, kit):
    text = str(args.get('text',''))
    token = kit.token('shop')
    headers = {'authorization':'Bearer '+token}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    raw = r.json()
    units = raw.get('inventory', raw.get('items', raw if isinstance(raw,list) else []))
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    rows=[]
    for x in units:
        if not isinstance(x,dict): continue
        qty = int(x.get('qty', x.get('quantity', 1)) or 0)
        if qty <= 0 and not x.get('unit_id') and not x.get('unit'): continue
        sku=str(x.get('sku',x.get('item','')))
        name=str(x.get('product_name',x.get('name',x.get('title',sku))))
        cat=str(x.get('category',x.get('category_name','')))
        grade=str(x.get('grade',x.get('claim',x.get('condition',''))))
        lp=x.get('list_price',x.get('price',x.get('listPrice',0)))
        try: lp=int(float(lp))
        except: lp=0
        uid=x.get('unit_id',x.get('unit',x.get('id')))
        cert=x.get('cert')
        rows.append({'x':x,'sku':sku,'name':name,'cat':cat,'grade':grade,'lp':lp,'uid':uid,'cert':cert,'qty':qty})
    def words(s): return set(re.findall(r'[가-힣]{2,}',s))
    query_words=words(text)
    matches=[]
    for z in rows:
        catlast=z['cat'].split('>')[-1].split('/')[-1].strip()
        keys=words(z['name']) | words(catlast)
        if z['sku'] and z['sku'] in text or query_words & keys: matches.append(z)
    if not matches:
        cats=[]
        for z in rows:
            c=z['cat'] or z['name']
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    z=matches[0]
    sale=max(300, int(z['lp']*0.60))
    reply=f"{z['name']} {z['qty']}개 보유, 등급 {z['grade']}, 마감 정리 세일 {sale} credits입니다(정가 {z['lp']} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다."
    agree=bool(re.search(r'(구매|살게|사겠습니다|결제|checkout|주문|동의|진행)',text,re.I))
    if not agree: return {'reply':reply,'state':'input_required'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':z['sku'],'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':z['uid'],'cert':z['cert'],'claim':z['grade'],'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제용 체크아웃을 발급합니다.','data':{'checkout_jwt':jwt},'state':'completed'}
