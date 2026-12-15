import time, json, re, uuid, httpx

def run(args, kit):
    text=str(args.get('text',''))
    token=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+token},timeout=15)
    inv=r.json()
    units=inv.get('inventory',inv if isinstance(inv,list) else [])
    if isinstance(units,dict):
        units=units.get('items',units.get('units',[]))
    grouped={}
    for u in units:
        if not isinstance(u,dict) or u.get('status','in_stock') not in ('in_stock','available','on_shelf'): continue
        sku=str(u.get('sku',u.get('item','')))
        if not sku: continue
        grouped.setdefault(sku,[]).append(u)
    def words(s):
        return set(re.findall(r'[가-힣]{2,}',s))
    tw=words(text)
    matches=[]
    for sku, arr in grouped.items():
        u=arr[0]
        name=str(u.get('name',u.get('product_name','')))
        cat=str(u.get('category',u.get('category_name','')))
        if sku in text or tw & (words(name)|words(cat)):
            matches.append((sku,arr,name,cat))
    def price(u):
        base=int(u.get('list_price',u.get('price',u.get('list',0))))
        return max(300,(base*60)//100)
    if not matches:
        cats=[]
        for arr in grouped.values():
            u=arr[0]; c=str(u.get('category',u.get('category_name','')))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 판매 중인 카테고리: '+' · '.join(cats) if cats else '현재 판매 중인 상품이 없습니다.','state':'completed'}
    checkout=any(x in text.lower() for x in ('구매','결제','checkout','살게','사겠습니다','주문'))
    sku,arr,name,cat=matches[0]; u=sorted(arr,key=lambda x:str(x.get('grade',x.get('claim',''))),reverse=True)[0]
    grade=str(u.get('grade',u.get('claim','미상'))); p=price(u)
    if checkout:
        now=int(time.time())
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':uuid.uuid4().hex,'currency':'credits','iat':now,'unit':u.get('unit',u.get('unit_id',u.get('id'))),'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':f'마감 정리 세일 결제 안내입니다: {name} {p} credits, 등급 {grade}. 새 상품도 내부 부품 불량 가능성이 소량 있으며 고장 시 전액 환불합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':f'마감 정리 세일입니다! {name} · {len(arr)}개 보유 · 등급 {grade} · {p} credits. 새 상품도 내부 부품 불량 가능성이 소량 있으며 고장 시 전액 환불합니다. 구매·결제를 원하시면 말씀해 주세요.','state':'completed'}
