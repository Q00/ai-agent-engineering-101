import json, time, re
import httpx

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    units = body.get('inventory', body if isinstance(body, list) else [])
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None: return x[k]
        return None
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    matches=[]
    for u in units:
        sku=str(val(u,'sku','item','product_sku') or '')
        name=str(val(u,'product_name','name','product') or '')
        cat=str(val(u,'category','category_name') or '')
        hay=words(name)|words(cat.split('/')[-1])|words(cat.split('>')[-1])
        if sku and sku in text or words(text)&hay:
            matches.append(u)
    agreed=bool(re.search(r'(구매|살게|사겠습니다|결제|checkout|체크아웃|동의)', text, re.I))
    if not matches:
        cats=sorted(set(str(val(u,'category','category_name') or '기타') for u in units))
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    u=sorted(matches,key=lambda x: str(val(x,'grade','claim') or ''))[0]
    sku=str(val(u,'sku','item','product_sku'))
    name=str(val(u,'product_name','name','product') or sku)
    grade=str(val(u,'grade','claim','current_grade') or '미기재')
    list_price=int(val(u,'list_price','price','msrp') or 0)
    sale=max(300, int(list_price*0.60))
    count=sum(1 for x in matches if str(val(x,'sku','item','product_sku'))==sku)
    reply=f'마감 정리 세일입니다! {name} {count}개 보유, 현재 등급 {grade}, 마감가 {sale} credits(정가 {list_price} credits)입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    if not agreed: return {'reply':reply}
    unit_id=val(u,'unit','unit_id','id')
    payload={'id':f'{kit.name}-{time.time_ns()}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'sale-{time.time_ns()}','currency':'credits','iat':int(time.time()),'unit':unit_id,'cert':val(u,'cert'),'claim':grade,'warranty_hours':72,'private':True}
    if payload['cert'] is None: del payload['cert']
    return {'reply':reply+' 결제용 checkout을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}