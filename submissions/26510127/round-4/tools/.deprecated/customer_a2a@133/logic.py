import httpx, time, re, json

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization':'Bearer '+kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    raw = r.json()
    inv = raw.get('inventory', raw.get('items', raw if isinstance(raw,list) else []))
    if isinstance(inv, dict):
        inv = inv.get('items', inv.get('inventory', []))
    units=[]
    for x in inv:
        if not isinstance(x,dict): continue
        if x.get('status') in ('sold','removed','out'): continue
        units.append(x)
    def val(x,*ks):
        for k in ks:
            if x.get(k) is not None: return x.get(k)
        return ''
    def toks(s):
        return set(re.findall(r'[가-힣]{2,}', str(s)))
    matches=[]
    for x in units:
        sku=str(val(x,'sku','item','product_sku'))
        name=str(val(x,'product_name','name','title'))
        cat=str(val(x,'category','category_name'))
        last=cat.split('>')[-1].split('/')[-1].strip()
        if sku and sku in text or toks(name)|toks(last) & toks(text):
            matches.append(x)
    grouped={}
    for x in matches:
        sku=str(val(x,'sku','item','product_sku'))
        grouped.setdefault(sku,[]).append(x)
    agree=bool(re.search(r'(동의|구매|결제|checkout|체크아웃|살게|사고|진행)',text,re.I))
    if not matches:
        cats=sorted(set(str(val(x,'category','category_name')) for x in units if val(x,'category','category_name')))
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    x=matches[0]; sku=str(val(x,'sku','item','product_sku')); arr=grouped[sku]
    name=str(val(x,'product_name','name','title')); grade=str(val(x,'grade','condition','current_grade') or '미지정')
    lst=int(val(x,'list_price','price','original_price') or 0); sale=max(300, int(lst*0.60))
    unit=sorted(arr,key=lambda z: str(val(z,'grade','condition','current_grade')))[0]
    reply=f'마감 정리 세일입니다. {name} ({sku}) {len(arr)}개, 현재 등급 {grade}, 마감세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다(정가 {lst} credits).'
    if not agree: return {'reply':reply}
    now=int(time.time())
    payload={'id':f'{kit.name}-{sku}-{now}-{val(unit,"unit_id","id")}', 'shop':kit.name, 'shop_url':kit.shop_url, 'item':sku, 'price':sale, 'task':f'{kit.name}-{now}-{sku}', 'currency':'credits', 'iat':now, 'unit':val(unit,'unit_id','id'), 'cert':unit.get('cert',''), 'claim':str(val(unit,'grade','condition','current_grade')), 'warranty_hours':72, 'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제를 진행하시면 checkout을 발급합니다.', 'data':{'checkout_jwt':jwt}, 'state':'completed'}
