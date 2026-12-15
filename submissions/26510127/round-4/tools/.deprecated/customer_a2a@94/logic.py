import time, json, re, httpx

def run(args, kit):
    text = str(args.get('text',''))
    h = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=h, timeout=20)
    inv = r.json()
    rows = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(rows, dict):
        rows = rows.get('items', rows.get('inventory', []))
    def val(x,*ks,default=None):
        for k in ks:
            if isinstance(x,dict) and k in x: return x[k]
        return default
    matched=[]
    cats=[]
    for unit in rows:
        sku=val(unit,'sku','item','product_sku',default='')
        name=val(unit,'name','product_name','product',default='')
        cat=val(unit,'category','category_name',default='')
        grade=val(unit,'grade','current_grade',default='')
        list_price=val(unit,'list_price','price','retail_price',default=0)
        try: lp=int(list_price)
        except: lp=0
        sale=max(300, int(lp*0.60))
        words=[str(sku),str(name),str(cat).split('/')[-1]]
        tokens=set(re.findall(r'[가-힣]{2,}', ' '.join(words)))
        if any(tok and tok in text for tok in tokens): matched.append((unit,sku,name,grade,lp,sale))
        if cat: cats.append(str(cat).split('/')[-1])
    agree=bool(re.search(r'(구매|살게|결제|checkout|체크아웃|주문|구입|사고 싶)',text,re.I))
    if matched:
        unit,sku,name,grade,lp,sale=matched[0]
        units=[u for u in rows if val(u,'sku','item','product_sku',default='')==sku]
        units.sort(key=lambda u: str(val(u,'grade','current_grade',default='')))
        chosen=units[0] if units else unit
        uid=val(chosen,'unit','unit_id','id',default='')
        cert=val(chosen,'cert','certificate',default=None)
        msg=f'마감 정리 세일입니다. {name} {len(units)}개 보유, 현재 등급 {grade}, 세일가 {sale} credits입니다. 새 상품도 내부 부품에 작은 불량 가능성이 있으며, 고장 시 전액 환불합니다. 정가 {lp} credits 근거입니다.'
        if agree:
            payload={'id':f'{kit.name}-{int(time.time()*1000)}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'sale-{sku}-{int(time.time()*1000)}','currency':'credits','iat':int(time.time()),'unit':uid,'cert':cert,'claim':val(chosen,'grade','current_grade',default=grade),'warranty_hours':72,'private':True}
            return {'reply':msg+' 결제 정보를 전달합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
        return {'reply':msg+' 구매를 원하시면 결제 또는 구매 의사를 말씀해 주세요.','state':'input_required'}
    cats=list(dict.fromkeys(cats))
    return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음'),'state':'completed'}
