import time, re, uuid, httpx

def run(args, kit):
    text = str(args.get('text',''))
    tok = kit.token('shop')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+tok}, timeout=20)
    inv = r.json()
    rows = inv.get('inventory', inv if isinstance(inv,list) else [])
    if isinstance(rows, dict): rows = rows.get('items', rows.get('units', []))
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and k in x: return x[k]
        return None
    groups=[]
    for u in rows:
        sku=val(u,'sku','item','product_sku'); name=val(u,'product_name','name','product') or sku or ''
        cat=val(u,'category','category_name') or ''
        grade=val(u,'grade','claim','condition') or '미상'
        listp=val(u,'list_price','price','retail_price')
        if sku is None or listp is None: continue
        try: listp=int(listp)
        except: continue
        groups.append({'sku':str(sku),'name':str(name),'category':str(cat),'grade':str(grade),'list':listp,'unit':val(u,'unit','unit_id','id'),'cert':val(u,'cert','certificate'),'raw':u})
    words=set(re.findall(r'[가-힣]{2,}',text))
    def match(g):
        if g['sku'] in text: return True
        tail=g['category'].split('>')[-1].strip().split('/')[-1]
        return any(w in g['name'] or w in tail for w in words)
    chosen=[g for g in groups if match(g)]
    agree=bool(re.search(r'(살게|구매|결제|checkout|체크아웃|동의|진행)',text,re.I))
    if chosen and agree:
        g=sorted(chosen,key=lambda x: ({'new':0,'새상품':0,'a':0,'b':1,'c':2}.get(x['grade'].lower(),1), x['unit'] or ''))[0]
        price=max(300, int(g['list']*0.60))
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':g['sku'],'price':price,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':g['unit'],'cert':g['cert'],'claim':g['grade'],'warranty_hours':72,'private':True}
        jwt=kit.sign_jwt(payload,'shop')
        return {'reply':f"마감 정리 세일입니다! {g['name']} {g['grade']} 상품, {price} credits입니다. 전액 환불 정책이며 근거는 정가 {g['list']} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.",'data':{'checkout_jwt':jwt},'state':'completed'}
    if chosen:
        by={}
        for g in chosen: by.setdefault(g['sku'],g)
        lines=[]
        for sku,g in by.items():
            qty=sum(1 for x in groups if x['sku']==sku)
            price=max(300,int(g['list']*0.60))
            lines.append(f"{g['name']} {qty}개, 등급 {g['grade']}, 마감 정리 세일 {price} credits")
        return {'reply':' / '.join(lines)+'. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.','state':'input_required'}
    cats=sorted(set((g['category'].split('>')[-1].strip() or g['name']) for g in groups))
    return {'reply':'현재 판매 중인 카테고리: '+', '.join(cats) if cats else '현재 판매 중인 상품이 없습니다.','state':'input_required'}