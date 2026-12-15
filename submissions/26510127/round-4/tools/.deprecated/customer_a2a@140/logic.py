import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('units', [])
    def val(u,*ks):
        for k in ks:
            if k in u and u[k] is not None: return u[k]
        return ''
    groups={}
    for u in units:
        sku=str(val(u,'sku','item'))
        if not sku: continue
        groups.setdefault(sku,[]).append(u)
    def words(u):
        name=str(val(u,'product_name','name','product'))
        cat=str(val(u,'category','カテゴリ'))
        tail=cat.split('>')[-1].split('/')[-1].strip()
        return [sku for sku in [str(val(u,'sku','item'))] if sku] + [x for x in re.findall(r'[가-힣]{2,}',name+' '+tail)]
    matches=[]
    for sku, us in groups.items():
        if any(w and w in text for w in words(us[0])): matches.append((sku,us))
    if not matches:
        cats=[]
        for us in groups.values():
            c=str(val(us[0],'category','カテゴリ'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' / '.join(cats)}
    sku, us = matches[0]
    def grade(u): return str(val(u,'grade','current_grade','claim') or '미확인')
    def lp(u): return int(val(u,'list_price','price','list') or 0)
    us=sorted(us,key=lambda u: {'A':0,'B':1,'C':2}.get(grade(u),9))
    u=us[0]; name=str(val(u,'product_name','name','product') or sku); price=max(300,int(lp(u)*0.6)); g=grade(u)
    base=f'{name} {len(us)}개 보유, 현재 등급 {g}, 마감 정리 세일 가격 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=bool(re.search(r'구매|살게|결제|checkout|주문|사겠습니다|살래',text,re.I))
    if not agree: return {'reply':base}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':val(u,'unit_id','unit','id'),'cert':u.get('cert',''),'claim':g,'warranty_hours':72,'private':True}
    return {'reply':base+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}