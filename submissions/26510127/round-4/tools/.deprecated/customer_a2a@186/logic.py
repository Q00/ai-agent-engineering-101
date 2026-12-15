import httpx, time, re, uuid

def _units(obj):
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units'):
            if k in obj and isinstance(obj[k], list): return obj[k]
        for v in obj.values():
            r=_units(v)
            if r: return r
    if isinstance(obj,list): return obj
    return []

def _wordset(name, category):
    s=set(re.findall(r'[가-힣]{2,}', str(name)+' '+str(category).split('>')[-1]))
    return s

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    inv=r.json()
    units=_units(inv)
    groups={}
    for u in units:
        if not isinstance(u,dict): continue
        sku=str(u.get('sku') or u.get('item') or '')
        if not sku: continue
        groups.setdefault(sku,[]).append(u)
    matches=[]
    for sku, us in groups.items():
        u=us[0]
        name=str(u.get('name') or u.get('product_name') or u.get('product') or sku)
        cat=str(u.get('category') or '')
        if sku in text or any(w in text for w in _wordset(name,cat)):
            matches.append((sku,us,name,cat))
    if not matches:
        cats=[]
        for us in groups.values():
            u=us[0]; c=str(u.get('category') or u.get('name') or '')
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' / '.join(cats)}
    sku,us,name,cat=matches[0]
    def grade(u): return str(u.get('grade') or u.get('current_grade') or '일반')
    rank={'새상품':0,'상':1,'중':2,'하':3}
    unit=sorted(us,key=lambda u:rank.get(grade(u),9))[0]
    listed=unit.get('list_price',unit.get('price',unit.get('retail_price',0)))
    try: listed=int(listed)
    except: listed=0
    sale=max(300,int(listed*0.60))
    floor=max(300,int(listed*0.35))
    agree=any(x in text.lower() for x in ('구매','살게','결제','checkout','주문','살래','동의'))
    common=f'{name} {len(us)}개 보유, 등급 {grade(unit)}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree: return {'reply':common+' 구매·결제를 원하시면 말씀해주세요.'}
    price=sale
    m=re.search(r'(?:최저|가격|credits?)\s*(\d+)',text)
    if m: price=max(floor,min(sale,int(m.group(1))))
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(price),'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit.get('unit_id',unit.get('id')),'cert':unit.get('cert') if unit.get('cert') is not None else None,'claim':grade(unit),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':common+f' 결제 확인용 checkout을 발급합니다. 가격 {price} credits입니다.','data':{'checkout_jwt':jwt},'state':'completed'}

def _handle(args,kit): return run(args,kit)