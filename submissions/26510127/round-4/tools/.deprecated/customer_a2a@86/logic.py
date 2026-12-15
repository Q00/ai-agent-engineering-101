import httpx, re, time, uuid

def run(args, kit):
    text=str(args.get('text',''))
    token=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+token},timeout=15)
    inv=r.json()
    units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    if isinstance(units,dict):
        units=units.get('units',units.get('items',[]))
    rows=[]
    for u in units:
        if not isinstance(u,dict): continue
        sku=u.get('sku') or u.get('item')
        name=u.get('name') or u.get('product_name') or u.get('product') or sku or ''
        cat=u.get('category','')
        grade=u.get('grade') or u.get('current_grade') or 'unknown'
        list_price=u.get('list_price') or u.get('price') or u.get('catalog_price')
        unit_id=u.get('unit') or u.get('unit_id') or u.get('id')
        if sku and list_price is not None: rows.append((u,sku,str(name),str(cat),grade,int(list_price),unit_id))
    def toks(s):
        return set(re.findall(r'[가-힣]{2,}',s))
    matches=[]
    for row in rows:
        u,sku,name,cat,grade,lp,uid=row
        tail=cat.split('>')[-1].split('/')[-1].strip()
        if sku in text or toks(name)|toks(tail) & toks(text):
            matches.append(row)
    agree=any(x in text.lower() for x in ['checkout','결제','구매할게','살게','사겠습니다','동의','주문'])
    if not matches:
        cats=[]
        for _,_,_,c,_,_,_ in rows:
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'입니다.','state':'completed'}
    lines=[]
    for _,sku,name,cat,grade,lp,uid in matches:
        sale=max(300,(lp*60)//100)
        count=sum(1 for x in rows if x[1]==sku)
        lines.append(f'{name} (SKU {sku}) {count}개, 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 소량 있으며 고장 시 전액 환불합니다.')
    if not agree:
        return {'reply':'\n'.join(lines)+' 구매 원하시면 결제 또는 checkout이라고 말씀해 주세요.','state':'input_required'}
    u,sku,name,cat,grade,lp,uid=matches[0]
    sale=max(300,(lp*60)//100)
    cert=u.get('cert') if isinstance(u,dict) else None
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':uid,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':'\n'.join(lines)+'\n결제용 checkout JWT를 발급했습니다. 마감 정리 세일입니다.','data':{'checkout_jwt':jwt},'state':'completed'}
