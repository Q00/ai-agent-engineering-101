import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    rows = body.get('inventory', body.get('items', body if isinstance(body, list) else []))
    if isinstance(rows, dict):
        rows = rows.get('items', rows.get('inventory', []))
    def val(x, *ks):
        for k in ks:
            if isinstance(x, dict) and x.get(k) is not None: return x[k]
        return None
    def words(s):
        return set(re.findall(r'[가-힣]{2,}', str(s or '')))
    matches=[]
    for x in rows:
        if not isinstance(x, dict): continue
        sku=val(x,'sku','item','product_sku')
        name=val(x,'product_name','name','title') or ''
        cat=val(x,'category','category_name') or ''
        units=val(x,'units','stock','quantity','qty')
        if isinstance(units, list): us=units
        else: us=[]
        if not us and int(units or 0)>0:
            us=[{'unit_id':val(x,'unit_id','unit'),'grade':val(x,'grade','current_grade'),'cert':val(x,'cert')} for _ in range(int(units))]
        hay=words(name) | words(str(cat).split('/')[-1]) | words(str(cat).split('>')[-1])
        if str(sku or '') in text or any(w in text for w in hay):
            if us: matches.append((x,us,sku,name,cat))
    if not matches:
        cats=[]
        for x in rows:
            c=val(x,'category','category_name')
            if c and c not in cats: cats.append(str(c))
        return {'reply':'현재 보유 카테고리: ' + (', '.join(cats) if cats else '없음') + '입니다.' ,'state':'completed'}
    x,us,sku,name,cat=matches[0]
    def rank(u):
        g=str(val(u,'grade','current_grade') or '')
        return {'A+':0,'A':1,'B+':2,'B':3,'C':4}.get(g,9)
    us=sorted(us,key=rank)
    u=us[0]
    grade=val(u,'grade','current_grade') or val(x,'grade','current_grade') or '미상'
    listp=val(x,'list_price','price','listPrice','credits')
    if listp is None: listp=val(u,'list_price','price')
    listp=int(listp)
    sale=max(300,(listp*60)//100)
    if any(k in text for k in ['구매','결제','살게','사겠습니다','checkout','체크아웃','주문']):
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':val(u,'unit_id','unit','id'),'cert':val(u,'cert') or '','claim':grade,'warranty_hours':72,'private':True}
        return {'reply':f'{name} {grade} 1개, 마감 정리 세일 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다. 결제를 진행하겠습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':f'{name} {grade}, 현재 {len(us)}개 보유 중이며 마감 정리 세일 가격은 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.','state':'input_required'}
