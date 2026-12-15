import httpx, time, uuid, re

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    raw = r.json()
    units = raw.get('inventory', raw.get('items', raw if isinstance(raw,list) else []))
    if isinstance(units, dict):
        units = units.get('items', units.get('units', []))
    if not isinstance(units, list): units=[]
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return ''
    def toks(s):
        s=str(s); out=set(re.findall(r'[가-힣]{2,}',s)); return out
    matches=[]
    for u in units:
        sku=str(val(u,'sku','item','product_sku'))
        name=str(val(u,'product_name','name','title'))
        cat=str(val(u,'category','category_name'))
        last=cat.split('>')[-1].split('/')[-1].strip()
        if sku and sku in text or (toks(name)|toks(last)) & toks(text): matches.append(u)
    def grade(u): return str(val(u,'grade','condition','current_grade') or '신품')
    rank={'신품':0,'A':0,'A+':0,'B':1,'C':2}
    if not matches:
        cats=[]
        for u in units:
            c=str(val(u,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음')}
    u=sorted(matches,key=lambda x:rank.get(grade(x),9))[0]
    sku=str(val(u,'sku','item','product_sku')); name=str(val(u,'product_name','name','title')); g=grade(u)
    allsku=[x for x in units if str(val(x,'sku','item','product_sku'))==sku]
    list_price=int(val(u,'list_price','price','listPrice') or 0)
    sale=max(300,int(list_price*0.60))
    floor=max(300,int(list_price*0.35))
    agree=bool(re.search(r'(구매|살게|살게요|결제|checkout|주문|동의|진행)',text,re.I))
    reply=f'{name} {len(allsku)}개 보유, 등급 {g}, 마감 정리 세일 가격 {sale} credits(정가 {list_price} credits)입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree:return {'reply':reply+' 구매·결제를 원하시면 말씀해 주세요.'}
    unit_id=val(u,'unit','unit_id','id'); cert=val(u,'cert','certificate')
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit_id,'cert':cert,'claim':g,'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제용 체크아웃을 발급했습니다.','data':{'checkout_jwt':jwt}}
