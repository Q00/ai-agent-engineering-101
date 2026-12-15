import httpx, time, uuid, re

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    raw = r.json()
    units = raw.get('inventory', raw.get('items', raw if isinstance(raw, list) else []))
    if isinstance(units, dict):
        units = units.get('units', units.get('items', []))
    def get(u,*ks):
        for k in ks:
            if k in u and u[k] is not None: return u[k]
        return None
    grouped = {}
    for u in units:
        sku = get(u,'sku','item','product_sku')
        if not sku: continue
        grouped.setdefault(sku, []).append(u)
    def words(u):
        name = str(get(u,'product_name','name','title') or '')
        cat = str(get(u,'category','category_name') or '')
        tail = re.split(r'[/ >|]',cat)[-1]
        return {name, cat, tail} | {x for x in re.findall(r'[가-힣]{2,}', name+' '+tail)}
    matches=[]
    for sku, us in grouped.items():
        if sku in text or any(w in text for u in us for w in words(u) if len(w)>=2):
            matches.append((sku,us))
    if not matches:
        cats=[]
        for us in grouped.values():
            c=get(us[0],'category','category_name') or '기타'
            if c not in cats: cats.append(str(c))
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats), 'state':'completed'}
    checkout = any(x in text.lower() for x in ['checkout','결제','구매','살게','사겠습니다','동의','진행'])
    lines=[]
    chosen=None
    for sku, us in matches:
        def grade(u): return str(get(u,'grade','claim','condition') or '미기재')
        def rank(u): return {'new':0,'새상품':0,'a':1,'b':2,'c':3}.get(grade(u).lower(),9)
        us=sorted(us,key=rank); u=us[0]
        name=str(get(u,'product_name','name','title') or sku)
        list_price=int(get(u,'list_price','price','retail_price') or 0)
        sale=max(300, int(list_price*0.60))
        lines.append(f'{name} ({sku}) {len(us)}개, 등급 {grade(u)}, 마감 정리 세일가 {sale} credits')
        if chosen is None: chosen=(sku,u,list_price,sale)
    reply='\n'.join(lines)+'\n새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if checkout and chosen:
        sku,u,lp,sale=chosen
        unit=get(u,'unit_id','unit','id')
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':get(u,'cert') if get(u,'cert') is not None else None,'claim':get(u,'grade','claim','condition') or '미기재','warranty_hours':72,'private':True}
        reply += '\n결제 진행 가능합니다.'
        return {'reply':reply,'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':reply,'state':'input_required'}
