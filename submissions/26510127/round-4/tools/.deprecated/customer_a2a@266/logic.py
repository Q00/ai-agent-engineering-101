import httpx, time, re

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=15)
    r.raise_for_status()
    body = r.json()
    rows = body.get('inventory', body if isinstance(body,list) else [])
    if isinstance(rows, dict): rows = rows.get('items', rows.get('units', []))
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return ''
    groups = {}
    for u in rows:
        sku = str(val(u,'sku','item','product_sku'))
        if not sku: continue
        groups.setdefault(sku, []).append(u)
    matches=[]
    for sku, us in groups.items():
        u=us[0]; name=str(val(u,'product_name','name','product'))
        cat=str(val(u,'category','category_name'))
        words=set(re.findall(r'[가-힣]{2,}', name+' '+cat.rsplit('/',1)[-1]))
        if sku in text or any(w in text for w in words): matches.append((sku,us,name))
    if not matches:
        cats=[]
        for us in groups.values():
            c=str(val(us[0],'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'.','state':'completed'}
    sku, us, name = matches[0]
    rank={'A+':0,'A':1,'B':2,'C':3}
    us=sorted(us,key=lambda x:rank.get(str(val(x,'grade','claim')),9))
    u=us[0]
    grade=str(val(u,'grade','claim','current_grade'))
    list_price=int(val(u,'list_price','price','original_price') or 0)
    sale=max(300, int(list_price*0.6))
    wants=bool(re.search(r'(구매|살게|살게요|결제|체크아웃|checkout|주문|사고 싶)',text,re.I))
    reply=f'{name} {len(us)}개 보유, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not wants: return {'reply':reply,'state':'completed'}
    unit=str(val(u,'unit_id','unit','id'))
    payload={'id':f'{kit.name}-{int(time.time()*1000)}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'sale-{sku}-{int(time.time()*1000)}','currency':'credits','iat':int(time.time()),'unit':unit,'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':reply+' 결제 진행 가능합니다. 체크아웃 정보를 보내드립니다.','data':{'checkout_jwt':jwt},'state':'completed'}
