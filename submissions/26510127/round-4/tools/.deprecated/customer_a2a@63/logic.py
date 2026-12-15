import time,re,httpx

def run(args,kit):
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    inv=r.json()
    units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    text=str(args.get('text',''))
    groups={}
    for u in units:
        sku=u.get('sku') or u.get('item')
        name=u.get('product_name') or u.get('name') or u.get('product') or sku
        cat=str(u.get('category','')).split('>')[-1]
        words=set(re.findall(r'[가-힣]{2,}',str(name)))|set(re.findall(r'[가-힣]{2,}',cat))
        if (sku and sku in text) or any(w in text for w in words): groups.setdefault(sku,[]).append(u)
    if not groups:
        cats=sorted(set(str(u.get('category','')).split('>')[-1] for u in units))
        return {'reply':'현재 보유 카테고리: '+', '.join(cats),'state':'completed'}
    sku,arr=next(iter(groups.items()))
    arr=sorted(arr,key=lambda u:{'A':0,'B':1,'C':2}.get(str(u.get('grade','')),9))
    u=arr[0]
    name=u.get('product_name') or u.get('name') or sku
    grade=u.get('grade','')
    listed=int(u.get('list_price') or u.get('price') or 0)
    sale=max(300,int(listed*.60))
    base=f'{name} (SKU {sku}) {len(arr)}개 보유, 현재 등급 {grade}, 마감 정리 세일가 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다.'
    agree=any(x in text.lower() for x in ['구매','결제','checkout','살게','사겠습니다','주문'])
    if not agree: return {'reply':base+' 구매하시면 결제 도와드릴게요.','state':'completed'}
    now=int(time.time()*1000)
    payload={'id':f'{kit.name}-{now}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'sale-{now}','currency':'credits','iat':int(time.time()),'unit':u.get('unit') or u.get('unit_id') or u.get('id'),'cert':u.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':base+' 결제용 서명 토큰을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
