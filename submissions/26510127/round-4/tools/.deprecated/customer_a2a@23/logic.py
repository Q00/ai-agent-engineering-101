import time, uuid, re
import httpx

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    inv = r.json()
    rows = inv.get('inventory', inv if isinstance(inv, list) else [])
    if isinstance(rows, dict): rows = rows.get('items', rows.get('units', []))
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return ''
    matches=[]
    for u in rows:
        if not isinstance(u,dict): continue
        sku=str(val(u,'sku','item','product_sku'))
        name=str(val(u,'product_name','name','product'))
        cat=str(val(u,'category','category_name'))
        last=cat.split('>')[-1].strip()
        keys=[sku]
        keys += re.findall(r'[가-힣]{2,}',name)
        keys += re.findall(r'[가-힣]{2,}',last)
        if any(k and k in text for k in keys): matches.append(u)
    if not matches:
        cats=[]
        for u in rows:
            c=str(val(u,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음')}
    u=matches[0]
    sku=str(val(u,'sku','item','product_sku'))
    name=str(val(u,'product_name','name','product'))
    units=[x for x in rows if str(val(x,'sku','item','product_sku'))==sku]
    grade=str(val(u,'grade','current_grade','claim'))
    list_price=int(val(u,'list_price','price','retail_price') or 0)
    sale=max(300, int(list_price*0.60))
    unit=sorted(units,key=lambda x:str(val(x,'grade','current_grade')), reverse=True)[0]
    reply=f'{name} {len(units)}개, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=any(w in text for w in ['구매','결제','checkout','살게','사겠습니다','주문'])
    if not agree: return {'reply':reply}
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':val(unit,'unit_id','id','unit'),'cert':val(unit,'cert','certificate'),'claim':str(val(unit,'grade','current_grade','claim')),'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제용 checkout_jwt를 보내드립니다.','data':{'checkout_jwt':jwt},'state':'completed'}