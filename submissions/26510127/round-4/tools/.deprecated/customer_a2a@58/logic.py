import json, time, re, math, httpx

def run(args, kit):
    text = str(args.get('text',''))
    tok = kit.token('shop')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+tok}, timeout=15)
    r.raise_for_status()
    raw = r.json()
    units = raw.get('inventory', raw.get('items', raw if isinstance(raw,list) else []))
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return None
    grouped = {}
    for u in units:
        if not isinstance(u,dict): continue
        sku = val(u,'sku','item','product_sku')
        if not sku: continue
        grouped.setdefault(str(sku),[]).append(u)
    def grade(u): return str(val(u,'grade','current_grade') or '')
    rank={'A+':5,'A':4,'B':3,'C':2,'D':1}
    def best(xs): return sorted(xs,key=lambda u:rank.get(grade(u),0),reverse=True)[0]
    matches=[]
    for sku,xs in grouped.items():
        u=best(xs)
        name=str(val(u,'product_name','name','title') or sku)
        cat=str(val(u,'category','category_name') or '')
        tail=cat.split('>')[-1].strip() if cat else ''
        terms=[sku]+re.findall(r'[가-힣]{2,}',name+' '+tail)
        if any(t.lower() in text.lower() for t in terms): matches.append((sku,xs,u,name,cat))
    def price(u):
        lp=val(u,'list_price','price','msrp','listPrice')
        try: lp=int(lp)
        except: lp=0
        return max(300, int(lp*0.60))
    agree=bool(re.search(r'(구매|살게|사겠습니다|결제|checkout|체크아웃|진행|동의)',text,re.I))
    if not matches:
        cats=[]
        for xs in grouped.values():
            c=str(val(xs[0],'category','category_name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    sku,xs,u,name,cat=matches[0]
    p=price(u)
    low=max(300,int((int(val(u,'list_price','price','msrp','listPrice') or 0))*0.35))
    requested=None
    m=re.search(r'(?:\d[\d,]*)\s*(?:크레딧|credits?)?',text,re.I)
    if m:
        try: requested=int(m.group(0).replace(',','').split()[0])
        except: requested=None
    finalp=requested if requested is not None and low<=requested<=p else p
    reply=f'{name} {len(xs)}개 보유, 현재 등급 {grade(u)}, 마감 정리 세일 가격 {finalp} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if agree:
        unit=str(val(u,'unit_id','unit','id'))
        payload={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(finalp),'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':val(u,'cert') if val(u,'cert') is not None else None,'claim':grade(u),'warranty_hours':72,'private':True}
        return {'reply':reply+' checkout 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':reply,'state':'input_required'}
