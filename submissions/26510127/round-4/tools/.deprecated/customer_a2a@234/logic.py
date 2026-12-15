import httpx, time, re, uuid

def run(args, kit):
    token = kit.token('shop')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+token}, timeout=20)
    r.raise_for_status()
    raw = r.json()
    items = raw.get('inventory', raw) if isinstance(raw, dict) else raw
    if isinstance(items, dict): items = items.get('items', [])
    text = str(args.get('text',''))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None: return x[k]
        return None
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    matches=[]
    for u in items or []:
        sku=val(u,'sku','SKU','item')
        name=val(u,'product_name','productName','name') or ''
        cat=val(u,'category','category_name','categoryName') or ''
        last=str(cat).split('>')[-1].split('/')[-1].strip()
        if sku and str(sku) in text or (words(name)|words(last)) & words(text):
            matches.append(u)
    if not matches:
        cats=[]
        for u in items or []:
            c=val(u,'category','category_name','categoryName')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(map(str,cats)) if cats else '없음'), 'state':'completed'}
    u=sorted(matches,key=lambda x: {'A':0,'B':1,'C':2}.get(str(val(x,'grade','claim') or 'Z'),9))[0]
    sku=val(u,'sku','SKU','item'); name=val(u,'product_name','productName','name') or sku
    grade=val(u,'grade','claim','current_grade') or '미기재'
    units=[x for x in matches if val(x,'sku','SKU','item')==sku]
    list_price=int(val(u,'list_price','listPrice','price') or 0)
    sale=max(300, int(list_price*0.60))
    reply=f'마감 정리 세일입니다! {name} {len(units)}개 보유, 현재 등급 {grade}, 마감 세일가 {sale} credits입니다(정가 {list_price} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=bool(re.search(r'(구매|살게|결제|checkout|체크아웃|사겠습니다|동의)', text, re.I))
    if agree:
        unit=sorted(units,key=lambda x: {'A':0,'B':1,'C':2}.get(str(val(x,'grade','claim') or 'Z'),9))[0]
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':val(unit,'unit_id','unit','id'),'cert':val(unit,'cert') or '', 'claim':val(unit,'grade','claim','current_grade') or grade,'warranty_hours':72,'private':True}
        return {'reply':reply+' 결제 정보를 전달합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':reply,'state':'completed'}
