import httpx, time, uuid, re

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    inv=r.json()
    rows=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    if isinstance(rows,dict): rows=rows.get('items',[])
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return ''
    units=[]
    for x in rows:
        if not isinstance(x,dict): continue
        sku=str(val(x,'sku','item','id'))
        name=str(val(x,'name','product_name','product'))
        cat=str(val(x,'category','category_name'))
        grade=str(val(x,'grade','current_grade','condition'))
        uid=str(val(x,'unit','unit_id','id'))
        cert=val(x,'cert','certificate')
        lst=int(val(x,'list_price','price','list') or 0)
        units.append((x,sku,name,cat,grade,uid,cert,lst))
    words=set(re.findall(r'[가-힣]{2,}',text))
    hits=[]
    for u in units:
        _,sku,name,cat,grade,uid,cert,lst=u
        if sku and sku in text or any(w in name or w in cat.split('/')[-1] for w in words): hits.append(u)
    if not hits:
        cats=[]
        for u in units:
            c=u[3]
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    u=hits[0]; _,sku,name,cat,grade,uid,cert,lst=u
    qty=sum(1 for z in units if z[1]==sku)
    price=max(300,int(lst*0.60))
    agree=bool(re.search(r'(구매|살게|결제|checkout|체크아웃|주문|사겠습니다|살게요)',text,re.I))
    base=f'마감 정리 세일입니다! {name}({sku}) {qty}개 보유, 현재 등급 {grade}, 정가 {lst} credits 기준 세일가 {price} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree:return {'reply':base+' 구매·결제를 원하시면 말씀해 주세요.'}
    now=int(time.time())
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':now,'unit':uid,'cert':cert if cert else None,'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':base+' 결제용 서명 정보를 전달합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
