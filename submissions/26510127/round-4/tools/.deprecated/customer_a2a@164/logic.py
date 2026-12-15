import httpx, time, re, uuid

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    inv=r.json()
    rows=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    if isinstance(rows,dict): rows=rows.get('items',[])
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return None
    def words(s):
        return set(re.findall(r'[가-힣]{2,}',str(s or '')))
    matches=[]
    for x in rows:
        qty=int(val(x,'quantity','qty','count','units_count') or 0)
        units=val(x,'units','stock') or []
        if isinstance(units,dict): units=list(units.values())
        if not units and qty: units=[{} for _ in range(qty)]
        sku=str(val(x,'sku','item','product_sku') or '')
        name=str(val(x,'name','product_name','product') or '')
        cat=str(val(x,'category','category_name') or '')
        if qty<=0 or not (sku in text or words(name)|words(cat) & words(text)): continue
        lp=int(val(x,'list_price','price','list') or 0)
        sale=max(300,int(lp*0.60))
        unit=sorted(units,key=lambda u:{'A':0,'B':1,'C':2}.get(str(val(u,'grade','claim') or 'C'),3))[0]
        matches.append((x,sku,name,qty,lp,sale,unit))
    if not matches:
        cats=sorted(set(str(val(x,'category','category_name') or '') for x in rows if int(val(x,'quantity','qty','count') or 0)>0))
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats)}
    x,sku,name,qty,lp,sale,unit=matches[0]
    grade=str(val(unit,'grade','claim') or val(x,'grade','claim') or 'C')
    base=f'{name} {qty}개 보유, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. 정가 {lp} credits 기준입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    low=' '.join([text.lower(),str(args.get('data','')).lower()])
    if any(k in low for k in ['checkout','결제','구매','살게요','구매할게','동의','주문']):
        now=int(time.time())
        u=str(val(unit,'id','unit_id','unit') or '')
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':now,'unit':u,'cert':val(unit,'cert') if val(unit,'cert') is not None else '', 'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':base+' 결제용 checkout을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
    return {'reply':base+' 원하시면 checkout 또는 결제를 말씀해주세요.'}
