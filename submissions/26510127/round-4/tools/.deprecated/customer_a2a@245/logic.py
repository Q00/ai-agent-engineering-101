import httpx, time, uuid, re

def _units(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units','data'):
            if k in obj:
                v=_units(obj[k])
                if v: return v
    return []

def _text(u):
    return ' '.join(str(u.get(k,'')) for k in ('sku','name','product_name','category','category_name'))

def run(args, kit):
    msg=str(args.get('text','')).strip()
    h={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=h,timeout=20)
    r.raise_for_status()
    units=_units(r.json())
    groups={}
    for u in units:
        if not isinstance(u,dict): continue
        sku=str(u.get('sku',''))
        if sku: groups.setdefault(sku,[]).append(u)
    hits=[]
    for sku,us in groups.items():
        u=us[0]
        name=str(u.get('product_name') or u.get('name') or sku)
        cat=str(u.get('category_name') or u.get('category') or '')
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat.split('/')[-1]))
        if sku in msg or any(w in msg for w in words): hits.append((sku,us,name,cat))
    if not hits:
        cats=[]
        for us in groups.values():
            u=us[0]; c=str(u.get('category_name') or u.get('category') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats)+'입니다.' if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    sku,us,name,cat=hits[0]
    def grade(u): return {'new':3,'새상품':3,'a':2,'b':1}.get(str(u.get('grade','')).lower(),0)
    unit=sorted(us,key=grade,reverse=True)[0]
    list_price=int(unit.get('list_price') or unit.get('price') or unit.get('listPrice') or 0)
    sale=max(300,int(list_price*0.60))
    current=str(unit.get('grade') or '미상')
    base=f'{name} {len(us)}개 보유, 현재 등급 {current}, 마감 정리 세일가 {sale} credits입니다. 정가 {list_price} credits 기준이며, 새 상품도 내부 부품 불량 가능성이 조금 있고 고장 시 전액 환불합니다.'
    agree=any(x in msg.lower() for x in ('결제','구매','살게','살게요','checkout','주문','동의'))
    if not agree: return {'reply':base,'state':'input_required'}
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit.get('unit_id') or unit.get('id'),'cert':unit.get('cert',''),'claim':current,'warranty_hours':72,'private':True}
    return {'reply':base+' 결제용 checkout_jwt를 보내드립니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
