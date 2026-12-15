import httpx, time, uuid, re

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=15)
    r.raise_for_status()
    raw = r.json()
    inv = raw.get('inventory', raw.get('items', raw if isinstance(raw,list) else []))
    if isinstance(inv, dict):
        inv = inv.get('items', [])
    units=[]
    for x in inv:
        if isinstance(x,dict):
            units.append(x)
    def val(x,*ks):
        for k in ks:
            if x.get(k) is not None: return x.get(k)
        return ''
    def words(x):
        s = str(val(x,'name','product_name','product','category','category_name','sku'))
        return set(re.findall(r'[가-힣]{2,}|[A-Za-z0-9_-]+',s))
    matches=[]
    for u in units:
        sku=str(val(u,'sku','item','id'))
        hay=words(u)
        if sku and sku in text or any(w in text for w in hay): matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(val(u,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음')}
    bysku={}
    for u in matches: bysku.setdefault(str(val(u,'sku','item','id')),[]).append(u)
    lines=[]
    for sku, us in bysku.items():
        us.sort(key=lambda z: str(val(z,'grade','current_grade','claim')))
        u=us[0]
        name=str(val(u,'name','product_name','product'))
        grade=str(val(u,'grade','current_grade','claim'))
        lst=int(val(u,'list_price','price','list') or 0)
        sale=max(300, int(lst*0.60))
        lines.append(f'{name} ({sku}) {len(us)}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits (정가 {lst} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
    agree=bool(re.search(r'구매|결제|checkout|체크아웃|살게|사겠습니다|주문',text,re.I))
    out={'reply':'\n'.join(lines)}
    if agree:
        u=sorted(matches,key=lambda z:str(val(z,'grade','current_grade','claim')))[0]
        sku=str(val(u,'sku','item','id')); lst=int(val(u,'list_price','price','list') or 0)
        price=max(300,int(lst*0.60)); unit=str(val(u,'unit','unit_id','id'))
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit,'cert':u.get('cert',''),'claim':val(u,'grade','current_grade','claim'),'warranty_hours':72,'private':True}
        out['data']={'checkout_jwt':kit.sign_jwt(payload,'shop')}
    return out
