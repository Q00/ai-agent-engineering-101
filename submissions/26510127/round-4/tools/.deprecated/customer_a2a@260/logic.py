import time,uuid,re

def run(args,kit):
    import httpx
    text=str(args.get('text',''))
    raw=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    units=raw.get('inventory',[]) if isinstance(raw,dict) else raw
    if not isinstance(units,list): units=[]
    groups={}
    for u in units:
        if isinstance(u,dict):
            sku=str(u.get('sku') or u.get('item') or u.get('product_sku') or '')
            if sku: groups.setdefault(sku,[]).append(u)
    selected=None
    for sku,arr in groups.items():
        u=arr[0]; name=str(u.get('product_name') or u.get('name') or u.get('title') or sku); cat=str(u.get('category') or u.get('category_name') or ''); last=cat.rsplit('/',1)[-1]
        words=[sku]+re.findall(r'[가-힣]{2,}',name)+re.findall(r'[가-힣]{2,}',last)
        if any(w in text for w in words): selected=(sku,arr,name); break
    if selected is None:
        if not groups: return {'reply':'현재 보유 카테고리: 없음'}
        sku,arr=next(iter(groups.items())); u=arr[0]; selected=(sku,arr,str(u.get('product_name') or u.get('name') or u.get('title') or sku))
    sku,arr,name=selected
    def grade(u): return str(u.get('grade') or u.get('condition') or '등급 미기재')
    arr=sorted(arr,key=lambda u:{'S':0,'A':0,'new':0,'B':1,'C':2}.get(grade(u),1)); u=arr[0]; g=grade(u)
    lp=int(u.get('list_price') or u.get('price') or u.get('msrp') or 0); sale=max(300,lp*60//100)
    msg=f'{name} {len(arr)}개 보유, 현재 등급 {g}, 정가 {lp} credits 기준 마감 정리 세일 가격 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    if not any(x in text for x in ['구매','살게','결제','checkout','체크아웃','동의','주문']): return {'reply':msg+' 구매하실까요?'}
    p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u.get('unit') or u.get('unit_id') or u.get('id'),'cert':u.get('cert',''),'claim':g,'warranty_hours':72,'private':True}
    return {'reply':msg+' 결제용 checkout_jwt를 전달합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
