import httpx, time, re

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    inv = r.json()
    rows = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(rows, dict): rows = rows.get('items', rows.get('inventory', []))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return ''
    groups={}
    for x in rows:
        if not isinstance(x,dict): continue
        sku=str(val(x,'sku','item','product_sku'))
        if not sku: continue
        name=str(val(x,'name','product_name','title','product'))
        cat=str(val(x,'category','category_name'))
        units=x.get('units', x.get('stock', []))
        if isinstance(units,int): units=[{} for _ in range(units)]
        if isinstance(units,dict): units=[units]
        units=[u for u in units if isinstance(u,dict)]
        if not units and x.get('unit_id'): units=[x]
        grade=str(val(x,'grade','current_grade'))
        lp=val(x,'list_price','price','unit_price')
        try: lp=int(lp)
        except: lp=0
        groups[sku]={'sku':sku,'name':name,'cat':cat,'units':units,'grade':grade,'lp':lp}
    hits=[]
    for g in groups.values():
        words=set(re.findall(r'[가-힣]{2,}', text))
        tail=g['cat'].split('>')[-1].split('/')[-1]
        if g['sku'] in text or any(w in g['name'] or w in tail for w in words): hits.append(g)
    if not hits:
        cats=' · '.join(sorted(set(g['cat'] for g in groups.values()))) or '현재 재고 없음'
        return {'reply':'현재 보유 카테고리: '+cats,'state':'completed'}
    g=hits[0]
    units=sorted(g['units'], key=lambda u: str(val(u,'grade','current_grade')), reverse=True)
    u=units[0] if units else {}
    grade=str(val(u,'grade','current_grade')) or g['grade']
    try: price=max(300, int(g['lp']*0.60))
    except: price=300
    agree=bool(re.search(r'구매|살게|결제|checkout|주문|동의|살래|사겠습니다',text,re.I))
    reply=f"{g['name']} {len(g['units'])}개 보유, 현재 등급 {grade}, 마감 정리 세일가 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다."
    out={'reply':reply,'state':'completed'}
    if agree:
        payload={'id':f"{kit.name}-{time.time_ns()}",'shop':kit.name,'shop_url':kit.shop_url,'item':g['sku'],'price':price,'task':f"sale-{time.time_ns()}",'currency':'credits','iat':int(time.time()),'unit':val(u,'unit_id','id','unit'),'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
        out['data']={'checkout_jwt':kit.sign_jwt(payload,'shop')}
    return out