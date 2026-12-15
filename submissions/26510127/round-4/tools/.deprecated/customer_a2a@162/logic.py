import httpx, re, time, uuid

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('units', [])
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return ''
    groups = {}
    for u in units:
        sku=str(val(u,'sku','item','product_sku'))
        if not sku: continue
        groups.setdefault(sku,[]).append(u)
    def words(u):
        name=str(val(u,'product_name','name','title'))
        cat=str(val(u,'category','カテゴリ'))
        last=re.split(r'[>/|,]',cat)[-1]
        return set(re.findall(r'[가-힣]{2,}',name+' '+last))
    matches=[]
    for sku, us in groups.items():
        if sku in text or any(w in text for u in us for w in words(u)):
            matches.append((sku,us))
    if not matches:
        cats=[]
        for us in groups.values():
            for u in us:
                c=str(val(u,'category','カテゴリ')).split('/')[-1]
                if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats), 'state':'completed'}
    sku, us = matches[0]
    def grade(u): return str(val(u,'grade','current_grade','condition'))
    rank={'new':0,'A':0,'S':0,'B':1,'C':2}
    u=sorted(us,key=lambda z:rank.get(grade(z),1))[0]
    listp=int(val(u,'list_price','price','msrp'))
    sale=max(300,int(listp*0.60))
    floor=max(300,int(listp*0.35))
    name=str(val(u,'product_name','name','title'))
    agree=bool(re.search(r'구매|살게|결제|checkout|체크아웃|동의',text,re.I))
    nums=[int(x.replace(',','')) for x in re.findall(r'\d[\d,]*',text)]
    chosen=sale
    if nums:
        p=nums[-1]
        if floor <= p <= sale: chosen=p
    reply=f'마감 정리 세일입니다. {name} {len(us)}개 보유, 현재 등급 {grade(u)}, 세일가 {sale} credits(정가 {listp} credits)입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if agree:
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':chosen,'task':str(args.get('task_id') or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':val(u,'unit_id','unit','id'),'cert':val(u,'cert','certificate'),'claim':grade(u),'warranty_hours':72,'private':True}
        reply += f' 결제 확인 후 {chosen} credits로 진행하겠습니다.'
        return {'reply':reply,'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':reply,'state':'input_required'}
