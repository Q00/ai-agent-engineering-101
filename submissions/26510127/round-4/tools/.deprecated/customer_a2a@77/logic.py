import base64, json, re, time, uuid
import httpx

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer ' + kit.token('shop')}, timeout=20)
    inv = r.json()
    rows = inv.get('inventory', inv.get('items', inv if isinstance(inv, list) else []))
    if isinstance(rows, dict):
        rows = rows.get('items', rows.get('inventory', []))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and k in x: return x[k]
        return None
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    matches=[]
    for x in rows:
        sku=val(x,'sku','item','product_sku')
        name=val(x,'name','product_name','product')
        cat=val(x,'category','category_name')
        hay=words(name) | words(str(cat).split('>')[-1]) | words(str(cat).split('/')[-1])
        if (sku and sku in text) or hay.intersection(words(text)):
            matches.append(x)
    if not matches:
        cats=[]
        for x in rows:
            c=val(x,'category','category_name')
            if c and c not in cats: cats.append(str(c))
        return {'reply':'현재 보유 카테고리: ' + ', '.join(cats), 'state':'completed'}
    x=matches[0]
    sku=val(x,'sku','item','product_sku')
    name=val(x,'name','product_name','product') or sku
    units=val(x,'units','stock','quantity','qty')
    if isinstance(units,list): count=len(units)
    else: count=units or 0
    unit_list=units if isinstance(units,list) else val(x,'unit_list','items') or []
    grade=val(x,'grade','current_grade') or (val(unit_list[0],'grade','current_grade') if unit_list and isinstance(unit_list[0],dict) else '미확인')
    list_price=int(val(x,'list_price','price','retail_price') or 0)
    sale=max(300, int(list_price*0.60))
    agree=bool(re.search(r'(구매|살게|살게요|결제|체크아웃|checkout|동의|진행)', text, re.I))
    reply=f'{name} {count}개, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree:
        return {'reply':reply, 'state':'completed'}
    if not unit_list: return {'reply':reply+' 현재 출고 가능한 단위가 없습니다.', 'state':'rejected'}
    unit=sorted(unit_list,key=lambda u: str(val(u,'grade','current_grade') or ''))[0]
    uid=val(unit,'unit','unit_id','id')
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':uid,'cert':val(unit,'cert') if val(unit,'cert') is not None else None,'claim':val(unit,'grade','current_grade') or grade,'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제 진행용 checkout을 준비했습니다.', 'data':{'checkout_jwt':jwt}, 'state':'completed'}
