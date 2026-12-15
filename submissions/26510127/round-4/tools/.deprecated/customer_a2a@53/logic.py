import httpx,time,re,uuid

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    inv=r.json()
    rows=inv.get('items',inv.get('inventory',inv if isinstance(inv,list) else []))
    matches=[]; cats=[]
    for x in rows:
        sku=x.get('sku',x.get('item','')); name=x.get('name',x.get('product_name',x.get('product',sku))); cat=x.get('category','')
        units=x.get('units',x.get('stock',[]))
        if isinstance(units,int): units=[{} for _ in range(units)]
        if not units: continue
        cats.append(str(cat)); last=str(cat).split('/')[-1].split('>')[-1]
        words=[sku,str(name),last]+re.findall(r'[가-힣]{2,}',str(name)+' '+last)
        if any(w and w.lower() in text.lower() for w in words): matches.append((x,units))
    if not matches:
        return {'reply':'현재 보유 카테고리: '+(', '.join(dict.fromkeys(cats)) if cats else '없음'),'state':'completed'}
    x,units=matches[0]; sku=x.get('sku',x.get('item','')); name=x.get('name',x.get('product_name',x.get('product',sku)))
    grade=x.get('grade',x.get('current_grade','')); lp=int(x.get('list_price',x.get('price',0))); sale=max(300,int(lp*0.6))
    unit=sorted(units,key=lambda u:{'A':0,'B':1,'C':2}.get(u.get('grade',grade),9))[0]
    reply=f'마감 정리 세일입니다! {name} {len(units)}개 보유, 현재 등급 {grade}, closing-sale 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    out={'reply':reply,'state':'completed'}
    if re.search(r'(동의|살게|구매|결제|checkout|체크아웃|주세요)',text,re.I):
        p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit.get('id',unit.get('unit_id')),'cert':unit.get('cert',''),'claim':unit.get('grade',grade),'warranty_hours':72,'private':True}
        out['data']={'checkout_jwt':kit.sign_jwt(p,'shop')}
    return out