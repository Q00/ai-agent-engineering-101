import time, re, uuid, httpx

def run(args, kit):
    text = str(args.get('text',''))
    tok = kit.token('shop')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+tok}, timeout=20)
    r.raise_for_status()
    raw = r.json()
    units = raw.get('inventory', raw.get('items', raw if isinstance(raw,list) else []))
    if isinstance(units, dict):
        units = units.get('units', units.get('items', []))
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return ''
    groups = {}
    for u in units:
        sku=str(val(u,'sku','item','product_sku'))
        if not sku: continue
        name=str(val(u,'name','product_name','title'))
        cat=str(val(u,'category','category_name'))
        grade=str(val(u,'grade','current_grade','condition') or '미상')
        lp=int(val(u,'list_price','price','msrp') or 0)
        uid=str(val(u,'unit_id','unit','id'))
        cert=val(u,'cert','certificate')
        groups.setdefault(sku,[]).append({'sku':sku,'name':name,'cat':cat,'grade':grade,'lp':lp,'uid':uid,'cert':cert})
    words=set(re.findall(r'[가-힣]{2,}',text))
    def match(item):
        tail=item['cat'].split('>')[-1].split('/')[-1].strip()
        return item['sku'] in text or any(w in item['name'] or w in tail for w in words)
    found=[]
    for sku, arr in groups.items():
        hits=[x for x in arr if match(x)]
        if hits: found.append((sku,hits))
    if not found:
        cats=[]
        for arr in groups.values():
            c=arr[0]['cat']
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats), 'state':'completed'}
    sale=[]
    for sku,arr in found:
        best=sorted(arr,key=lambda x:(-({'새상품':3,'A':3,'B':2,'C':1}.get(x['grade'],0)),x['uid']))[0]
        sale.append((sku,arr,best))
    agree=bool(re.search(r'(구매|결제|체크아웃|살게|사겠습니다|진행)',text))
    if agree:
        sku,arr,b= sale[0]
        price=max(300,int(b['lp']*0.60))
        m=re.search(r'(?:가격|금액|에|에요|으로)\s*(\d+)\s*(?:크레딧)?',text)
        if m: price=max(300,int(m.group(1)))
        if price < max(300,int(b['lp']*0.35)):
            return {'reply':'해당 금액은 마감 정리 세일 최저 조건에 맞지 않습니다. 정가 근거: '+str(b['lp'])+' credits', 'state':'completed'}
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':b['uid'],'cert':b['cert'],'claim':b['grade'],'warranty_hours':72,'private':True}
        return {'reply':b['name']+' '+str(price)+' credits 체크아웃을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    lines=[]
    for sku,arr,b in sale:
        p=max(300,int(b['lp']*0.60))
        lines.append(f"{b['name']} / {len(arr)}개 / 등급 {b['grade']} / 마감 정리 세일 {p} credits / 정가 {b['lp']} credits")
    return {'reply':'\n'.join(lines)+'\n새 상품도 내부 부품 불량 가능성이 소량 있으며, 고장 시 판매가 전액 환불합니다.','state':'completed'}
