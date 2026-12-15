import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv, list) else []))
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    groups = {}
    for u in units:
        if not isinstance(u, dict): continue
        sku = u.get('sku') or u.get('item')
        if not sku: continue
        groups.setdefault(sku, []).append(u)
    def val(u,*ks):
        for k in ks:
            if u.get(k) is not None: return u[k]
        return ''
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s)))
    found = []
    for sku, us in groups.items():
        u0 = us[0]
        name = str(val(u0,'product_name','name','product','title'))
        cat = str(val(u0,'category','category_name'))
        lastcat = cat.split('>')[-1].split('/')[-1].strip()
        if str(sku) in text or words(name+' '+lastcat) & words(text):
            found.append((sku,us,name,lastcat))
    if not found:
        cats = []
        for us in groups.values():
            u=us[0]; c=str(val(u,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + ', '.join(cats) if cats else '현재 보유 상품이 없습니다.', 'state':'completed'}
    checkout_words = ['구매','살게','살게요','결제','checkout','주문','진행','사겠습니다','사줘']
    wants = any(w in text.lower() for w in checkout_words)
    replies=[]
    for sku, us, name, lastcat in found:
        def grade(u): return str(val(u,'grade','condition','current_grade'))
        rank={'new':0,'A':0,'새상품':0,'B':1,'C':2}
        unit=sorted(us,key=lambda x:rank.get(grade(x),1))[0]
        listp=int(val(unit,'list_price','price','listPrice') or 0)
        price=max(300, int(listp*0.6))
        g=grade(unit) or '미기재'
        replies.append(f'{name} / 보유 {len(us)}개 / 등급 {g} / 마감 정리 세일가 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
        if wants:
            payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':val(unit,'unit','unit_id','id'),'cert':val(unit,'cert','certificate'),'claim':g,'warranty_hours':72,'private':True}
            replies.append('결제 진행용 checkout_jwt를 발급합니다.')
            jwt=kit.sign_jwt(payload,'shop')
    out={'reply':'\n'.join(replies)+'\n정가 기준 60%의 마감 정리 세일입니다.','state':'completed'}
    if wants: out['data']={'checkout_jwt':jwt}
    return out
