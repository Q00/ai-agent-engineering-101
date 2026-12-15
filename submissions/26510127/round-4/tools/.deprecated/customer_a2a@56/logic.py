import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    rows = body.get('inventory', body if isinstance(body, list) else [])
    if isinstance(rows, dict): rows = rows.get('items', rows.get('units', []))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and k in x and x[k] is not None: return x[k]
        return None
    def grade_rank(g):
        return {'new':5,'신품':5,'A':4,'B':3,'C':2,'D':1}.get(str(g),0)
    products=[]
    for x in rows:
        sku=val(x,'sku','item','product_sku')
        if not sku: continue
        name=str(val(x,'product_name','name','title') or sku)
        cat=str(val(x,'category','category_name') or '')
        listp=val(x,'list_price','price','unit_price')
        try: listp=int(listp)
        except: continue
        products.append((x,str(sku),name,cat,listp))
    query=text.lower()
    matches=[]
    for x,sku,name,cat,listp in products:
        words=set(re.findall(r'[가-힣]{2,}', name+' '+cat))
        if sku.lower() in query or any(w.lower() in query for w in words): matches.append((x,sku,name,cat,listp))
    if not matches:
        cats=[]
        for _,_,_,c,_ in products:
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    x,sku,name,cat,listp=matches[0]
    units=[z for z in products if z[1]==sku]
    unit_rows=[z[0] for z in units]
    unit_rows.sort(key=lambda z: grade_rank(val(z,'grade','claim','condition')), reverse=True)
    chosen=unit_rows[0]
    qty=len(unit_rows)
    grade=str(val(chosen,'grade','claim','condition') or '미기재')
    sale=max(300, int(listp*0.60))
    agree=any(k in text for k in ['구매','결제','체크아웃','checkout','살게','사겠습니다','동의','진행'])
    reply=f'마감 정리 세일입니다. {name}은 {qty}개 보유, 현재 등급 {grade}, 정가 {listp} credits 기준 세일가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    if agree:
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':val(chosen,'unit','unit_id','id'),'cert':val(chosen,'cert') or '','claim':grade,'warranty_hours':72,'private':True}
        payload['checkout_jwt']=kit.sign_jwt(payload,'shop')
        return {'reply':reply+' 결제를 진행하겠습니다.','data':{'checkout_jwt':payload['checkout_jwt']},'state':'completed'}
    return {'reply':reply+' 원하시면 결제를 진행하겠습니다.','state':'completed'}
