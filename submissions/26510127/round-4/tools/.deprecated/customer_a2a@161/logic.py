import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=15)
    r.raise_for_status()
    raw = r.json()
    inv = raw.get('inventory', raw) if isinstance(raw, dict) else raw
    if isinstance(inv, dict):
        units=[]
        for sku,v in inv.items():
            if isinstance(v,list):
                for u in v:
                    x=dict(u); x.setdefault('sku',sku); units.append(x)
            elif isinstance(v,dict):
                x=dict(v); x.setdefault('sku',sku); units.append(x)
    else: units = inv or []
    def val(u,*ks):
        for k in ks:
            if k in u and u[k] is not None: return u[k]
        return ''
    def words(s): return set(re.findall(r'[가-힣]{2,}', str(s)))
    matches=[]
    for u in units:
        sku=str(val(u,'sku','item','id'))
        name=str(val(u,'name','product_name','product','title'))
        cat=str(val(u,'category','category_name'))
        hay=words(name)|words(cat.split('/')[-1])|words(cat.split('>')[-1])
        if sku and sku in text or (hay and any(w in text for w in hay)):
            matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(val(u,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음'), 'state':'completed'}
    groups={}
    for u in matches: groups.setdefault(str(val(u,'sku','item','id')),[]).append(u)
    lines=[]
    for sku, us in groups.items():
        u=sorted(us,key=lambda z: {'A':0,'B':1,'C':2}.get(str(val(z,'grade','claim','condition')),9))[0]
        name=str(val(u,'name','product_name','product','title'))
        grade=str(val(u,'grade','claim','condition'))
        lp=int(val(u,'list_price','price','listPrice') or 0)
        sale=max(300,(lp*60)//100)
        lines.append(f'{name} {len(us)}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits (정가 {lp} credits)')
    reply='마감 정리 세일입니다! ' + ' / '.join(lines) + '. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    agreed=bool(re.search(r'(구매|결제|checkout|체크아웃|살게|사겠습니다|진행)', text, re.I))
    if not agreed: return {'reply':reply,'state':'completed'}
    sku, us = next(iter(groups.items()))
    u=sorted(us,key=lambda z: {'A':0,'B':1,'C':2}.get(str(val(z,'grade','claim','condition')),9))[0]
    lp=int(val(u,'list_price','price','listPrice') or 0); price=max(300,(lp*60)//100)
    now=int(time.time())
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':now,'unit':val(u,'unit','unit_id','id'),'cert':val(u,'cert','certificate') or None,'claim':val(u,'grade','claim','condition'),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제용 checkout을 준비했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}
