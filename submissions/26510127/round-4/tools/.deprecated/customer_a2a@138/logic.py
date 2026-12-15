import httpx, re, time, uuid

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=15)
    inv = r.json()
    rows = inv.get('inventory', inv) if isinstance(inv, dict) else inv
    if isinstance(rows, dict): rows = rows.get('items', rows.get('units', []))
    if not isinstance(rows, list): rows=[]
    units=[]
    for x in rows:
        if not isinstance(x,dict): continue
        if x.get('in_stock', x.get('stock', x.get('available',1))) in (0,False,'0',None): continue
        sku=x.get('sku') or x.get('item') or x.get('id')
        if not sku: continue
        name=x.get('product_name') or x.get('name') or x.get('product') or ''
        cat=x.get('category') or ''
        grade=x.get('grade') or x.get('current_grade') or 'unknown'
        price=int(x.get('list_price') or x.get('price') or x.get('msrp') or 0)
        uid=x.get('unit') or x.get('unit_id') or x.get('id')
        units.append({'raw':x,'sku':sku,'name':name,'cat':cat,'grade':grade,'price':price,'unit':uid,'cert':x.get('cert')})
    def words(s): return set(re.findall(r'[가-힣]{2,}',str(s)))
    qwords=words(text)
    matches=[]
    for u in units:
        suffix=str(u['cat']).split('/')[-1].split('>')[-1].strip()
        if str(u['sku']) in text or qwords & (words(u['name']) | words(suffix)):
            matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=u['cat'] or u['name']
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats)+'입니다.'}
    u=sorted(matches,key=lambda z: {'A':0,'A+':0,'B':1,'C':2}.get(str(z['grade']).upper(),9))[0]
    count=sum(1 for z in units if z['sku']==u['sku'])
    sale=max(300, int(u['price']*0.60))
    agree=bool(re.search(r'(구매|살게|살께|결제|checkout|체크아웃|진행|동의|주문)',text,re.I))
    base=f"{u['name']}({u['sku']}) {count}개 보유, 현재 등급 {u['grade']}, 정가 {u['price']} credits 기준 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다."
    if not agree: return {'reply':base+' 구매 원하시면 말씀해주세요.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':72,'private':True}
    return {'reply':base+' 체크아웃을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
