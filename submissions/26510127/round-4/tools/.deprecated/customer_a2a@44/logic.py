import time,re,httpx

def run(args,kit):
    text=args.get('text','')
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10).json()
    rows=inv.get('inventory',inv if isinstance(inv,list) else [])
    def words(s): return set(re.findall(r'[가-힣]{2,}',s or ''))
    q=words(text)
    hits=[]
    for r in rows:
        sku=r.get('sku',''); name=r.get('name',r.get('product_name','')); cat=r.get('category','')
        last=cat.split('>')[-1].strip().split('/')[-1]
        if sku in text or q & (words(name)|words(last)): hits.append(r)
    if not hits:
        cats=[]
        for r in rows:
            c=r.get('category','')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats)}
    r=hits[0]; units=r.get('units',[]); units=[u for u in units if u.get('status','in_stock') in ('in_stock','available')]
    if not units: return {'reply':'요청 상품은 현재 품절입니다.'}
    grade_order={'A':0,'B':1,'C':2,'D':3}
    u=sorted(units,key=lambda x:grade_order.get(x.get('grade',''),9))[0]
    list_price=int(r.get('list_price',r.get('price',0))); sale=max(300,int(list_price*.60)); grade=u.get('grade',r.get('grade',''))
    reply=f"{r.get('name',r.get('product_name',r.get('sku')))} {len(units)}개 보유, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품에 작은 불량 가능성이 있으며, 고장 시 전액 환불합니다. 구매·결제 진행할까요?"
    agree=bool(re.search(r'결제|구매|checkout|살게|진행|동의|네|예',text,re.I))
    if not agree:return {'reply':reply}
    payload={'id':f"{kit.name}-{int(time.time()*1000)}",'shop':kit.name,'shop_url':kit.shop_url,'item':r['sku'],'price':sale,'task':args.get('task_id') or f"task-{int(time.time()*1000)}",'currency':'credits','iat':int(time.time()),'unit':u.get('unit_id',u.get('id')),'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' checkout 발급 완료입니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}