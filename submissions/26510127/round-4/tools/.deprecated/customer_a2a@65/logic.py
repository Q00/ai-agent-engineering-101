import base64, json, re, time, uuid, httpx

def _items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units','data'):
            if isinstance(obj.get(k), (list,dict)): return _items(obj[k])
    return []

def _val(x,*ks,default=None):
    if not isinstance(x,dict): return default
    for k in ks:
        if k in x and x[k] is not None: return x[k]
    return default

def _grade_rank(g):
    return {'A+':5,'A':4,'B+':3,'B':2,'C':1}.get(str(g).upper(),0)

def run(args, kit):
    text=str(args.get('text',''))
    tok=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+tok},timeout=20)
    r.raise_for_status()
    rows=_items(r.json())
    units=[]
    for x in rows:
        if not isinstance(x,dict): continue
        sku=_val(x,'sku','SKU','item')
        name=_val(x,'product_name','name','product','title',default='')
        cat=str(_val(x,'category','category_name',default=''))
        grade=_val(x,'grade','current_grade','condition',default='')
        unit=_val(x,'unit','unit_id','id')
        if sku is not None and unit is not None:
            units.append({'sku':str(sku),'name':str(name),'category':cat,'grade':str(grade),'unit':unit,'cert':_val(x,'cert','certificate'),'list':_val(x,'list_price','price','retail_price','msrp')})
    words=set(re.findall(r'[가-힣]{2,}',text))
    matches=[]
    for u in units:
        hay=[u['sku'],u['name'],u['category'].split('>')[-1],u['category'].split('/')[-1]]
        if any(w==u['sku'] or any(w in h for h in hay if h) for w in words): matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=u['category'] or u['name']
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    bysku={}
    for u in matches: bysku.setdefault(u['sku'],[]).append(u)
    agree=bool(re.search(r'(구매|살게|살래|결제|체크아웃|checkout|동의|주문)',text,re.I))
    if agree and len(bysku)==1:
        sku,us=next(iter(bysku.items()))
        us.sort(key=lambda z:_grade_rank(z['grade']),reverse=True)
        u=us[0]
        lp=int(float(u['list'] or 0)); price=max(300,(lp*60)//100)
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':72,'private':True}
        return {'reply':f"마감 정리 세일로 {u['name']} {len(us)}개, 등급 {u['grade']}, {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    out=[]
    for sku,us in bysku.items():
        u=us[0]; lp=int(float(u['list'] or 0)); price=max(300,(lp*60)//100)
        out.append(f"{u['name']} {len(us)}개, 등급 {u['grade']}, 마감 정리 세일가 {price} credits")
    return {'reply':'마감 정리 세일입니다. '+'; '.join(out)+'. 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다. 원하시면 결제해 주세요.','state':'completed'}