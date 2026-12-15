import httpx,time,re,uuid

def run(args,kit):
    text=str(args.get('text') or '')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status()
    raw=r.json()
    if isinstance(raw,list): units=raw
    elif isinstance(raw,dict): units=raw.get('inventory') or raw.get('items') or raw.get('units') or []
    else: units=[]
    if isinstance(units,dict): units=units.get('items') or units.get('units') or []
    rows=[]
    for u in units:
        if not isinstance(u,dict): continue
        sku=str(u.get('sku') or u.get('item') or '')
        name=str(u.get('name') or u.get('product_name') or u.get('product') or '')
        cat=str(u.get('category') or '')
        grade=str(u.get('grade') or u.get('claim') or 'unknown')
        try: lp=int(u.get('list_price',u.get('price',u.get('msrp'))))
        except: continue
        uid=str(u.get('unit') or u.get('unit_id') or u.get('id') or '')
        rows.append((u,sku,name,cat,grade,lp,uid))
    q=text+' '+str(args.get('data') or '')
    qwords=set(re.findall(r'[가-힣]{2,}',q))
    matches=[]
    for row in rows:
        u,sku,name,cat,grade,lp,uid=row
        last=re.split(r'[>/]',cat)[-1].strip()
        if (sku and sku in q) or (set(re.findall(r'[가-힣]{2,}',name+' '+last)) & qwords): matches.append(row)
    if not matches:
        cats=[]
        for row in rows:
            if row[3] and row[3] not in cats: cats.append(row[3])
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'.','state':'completed'}
    row=sorted(matches,key=lambda x:(x[4].lower() not in ('a','a+','새상품','new'),x[5]))[0]
    u,sku,name,cat,grade,lp,uid=row
    sale=max(300,(lp*60)//100)
    count=sum(1 for x in rows if x[1]==sku)
    msg=f'마감 정리 세일입니다. {name}({sku}) {count}개, 현재 등급 {grade}, 마감세일가 {sale} credits입니다(정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=bool(re.search(r'(구매|살게|결제|checkout|체크아웃|주문|사고|살래|네)',text,re.I))
    if not agree: return {'reply':msg+' 구매·결제를 원하시면 말씀해 주세요.','state':'input_required'}
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':uid,'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':msg+' 결제용 서명을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
