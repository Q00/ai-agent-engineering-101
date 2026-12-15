import time, re, httpx

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status()
    body=r.json()
    rows=body.get('inventory',body.get('items',body if isinstance(body,list) else []))
    if isinstance(rows,dict): rows=rows.get('items',rows.get('inventory',[]))
    def v(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return None
    def ws(x): return set(re.findall(r'[가-힣]{2,}',str(x or '')))
    matches=[]
    for u in rows:
        sku=str(v(u,'sku','SKU') or '')
        name=str(v(u,'product_name','name','product') or '')
        cat=str(v(u,'category','category_name') or '')
        tail=re.split(r'[>/]',cat)[-1]
        if sku in text or any(w in text for w in ws(name)|ws(tail)): matches.append(u)
    if not matches:
        cats=[]
        for u in rows:
            c=str(v(u,'category','category_name') or '')
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'입니다.','state':'completed'}
    u=matches[0]; sku=str(v(u,'sku','SKU') or ''); name=str(v(u,'product_name','name','product') or sku)
    grade=str(v(u,'grade','current_grade','claim') or '미정')
    units=u.get('units') or u.get('stock') or []
    if isinstance(units,int): units=[{} for _ in range(units)]
    if not units and v(u,'unit_id','unit') is not None: units=[u]
    count=len(units) or int(v(u,'quantity','qty','count') or 0)
    lp=int(v(u,'list_price','price','msrp') or 0); sale=max(300,lp*60//100)
    reply=f'{name} {count}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'(구매|살게|사겠|결제|checkout|체크아웃|주문)',text,re.I): return {'reply':reply,'state':'input_required'}
    unit=sorted(units,key=lambda z:str(v(z,'grade','current_grade') or ''),reverse=True)[0] if units else u
    payload={'id':f'{kit.name}-{int(time.time()*1000)}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'sale-{sku}-{int(time.time()*1000)}','currency':'credits','iat':int(time.time()),'unit':v(unit,'unit_id','id','unit'),'cert':v(unit,'cert','certificate'),'claim':str(v(unit,'grade','current_grade') or grade),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 서명을 보내드립니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
