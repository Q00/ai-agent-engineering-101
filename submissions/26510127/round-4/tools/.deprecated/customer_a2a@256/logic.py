import httpx, time, uuid, math

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    r.raise_for_status()
    inv = r.json()
    rows = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(rows, dict):
        rows = rows.get('items', rows.get('inventory', []))
    units=[]
    for x in rows or []:
        if not isinstance(x,dict): continue
        if x.get('status') in ('sold','out','reserved'): continue
        units.append(x)
    def words(s):
        out=[]
        s=str(s or '')
        for w in s.replace('/',' ').replace('>',' ').replace('|',' ').split():
            if len(w)>=2 and any('\uac00'<=c<='\ud7a3' for c in w): out.append(w)
        return out
    matches=[]
    for u in units:
        sku=str(u.get('sku',u.get('item','')))
        name=str(u.get('product_name',u.get('name',u.get('product',sku))))
        cat=str(u.get('category',''))
        if sku and sku in text or any(w in text for w in words(name+' '+cat)):
            matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=str(u.get('category','미분류'))
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    bysku={}
    for u in matches: bysku.setdefault(str(u.get('sku',u.get('item',''))),[]).append(u)
    lines=[]
    for sku, arr in bysku.items():
        u=sorted(arr,key=lambda z: {'A':0,'B':1,'C':2}.get(str(z.get('grade','C')).upper(),3))[0]
        lst=int(u.get('list_price',u.get('price',u.get('list',0))))
        sale=max(300, math.floor(lst*0.60))
        lines.append(f"{u.get('product_name',u.get('name',sku))} ({sku}) {len(arr)}개, 현재 등급 {u.get('grade','미기재')}, 마감 정리 세일가 {sale} credits (정가 {lst} credits)")
    agree=any(k in text.lower() for k in ['결제','checkout','구매','살게','사겠습니다','주문','동의','진행'])
    reply='\n'.join(lines)+'\n마감 정리 세일입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    if not agree: return {'reply':reply}
    sku=str(matches[0].get('sku',matches[0].get('item','')))
    arr=bysku[sku]
    u=sorted(arr,key=lambda z: {'A':0,'B':1,'C':2}.get(str(z.get('grade','C')).upper(),3))[0]
    lst=int(u.get('list_price',u.get('price',u.get('list',0))))
    price=max(300, math.floor(lst*0.60))
    unit=str(u.get('unit_id',u.get('unit',u.get('id',''))))
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit,'cert':u.get('cert',''),'claim':u.get('grade',''),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제를 진행하겠습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
