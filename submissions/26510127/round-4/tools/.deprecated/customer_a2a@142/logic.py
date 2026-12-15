import httpx, time, re, math

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=15)
    r.raise_for_status()
    raw = r.json()
    rows = raw.get('inventory', raw) if isinstance(raw, dict) else raw
    if isinstance(rows, dict):
        rows = rows.get('items', rows.get('units', []))
    rows = rows or []
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and k in x and x[k] is not None: return x[k]
        return ''
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s)))
    matches=[]
    for u in rows:
        sku=str(val(u,'sku','item','product_sku'))
        name=str(val(u,'name','product_name','product'))
        cat=str(val(u,'category','category_name'))
        tail=cat.split('>')[-1].split('/')[-1].strip()
        keys=words(name)|words(tail)|({sku} if sku else set())
        if any(k and k in text for k in keys): matches.append(u)
    if not matches:
        cats=[]
        for u in rows:
            c=str(val(u,'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'.'}
    u=matches[0]
    sku=str(val(u,'sku','item','product_sku'))
    name=str(val(u,'name','product_name','product'))
    grade=str(val(u,'grade','claim','condition','current_grade'))
    unit=str(val(u,'unit','unit_id','id'))
    cert=val(u,'cert','certificate')
    list_price=int(val(u,'list_price','price','list') or 0)
    sale=max(300, math.floor(list_price*0.60))
    floor=max(300, math.floor(list_price*0.35))
    units=[x for x in rows if str(val(x,'sku','item','product_sku'))==sku]
    agree=bool(re.search(r'(구매|살게|사겠습니다|결제|체크아웃|checkout|동의)',text,re.I))
    nums=[int(x) for x in re.findall(r'\b\d{3,}\b',text)]
    price=nums[-1] if nums and floor<=nums[-1]<=sale else sale
    reply=f'{name} {len(units)}개 보유, 등급 {grade}, 마감 정리 세일 가격 {price} credits입니다. 정가 {list_price} credits 기준입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree: return {'reply':reply+' 구매·결제 원하시면 말씀해주세요.'}
    now=int(time.time())
    payload={'id':f'{kit.name}-{now}-{unit}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or f'task-{now}-{unit}'),'currency':'credits','iat':now,'unit':unit,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
