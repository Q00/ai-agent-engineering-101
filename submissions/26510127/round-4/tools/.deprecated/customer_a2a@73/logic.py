import httpx,time,re

def run(args,kit):
    text=args.get('text','')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    inv=r.json(); units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    if isinstance(units,dict): units=[dict(v,sku=k) if isinstance(v,dict) else {'sku':k,'qty':v} for k,v in units.items()]
    words=set(re.findall(r'[가-힣]{2,}',text)); matches=[]
    for u in units:
        sku=str(u.get('sku',u.get('item',''))); name=str(u.get('name',u.get('product_name',''))); cat=str(u.get('category',''))
        if sku in text or any(w in name or w in cat.split('/')[-1] or w in cat.split('>')[-1] for w in words): matches.append(u)
    if not matches:
        cats='、'.join(sorted({str(u.get('category','')) for u in units}))
        return {'reply':f'현재 보유 카테고리: {cats}'}
    u=sorted(matches,key=lambda x:str(x.get('grade',x.get('claim',''))),reverse=True)[0]
    sku=str(u.get('sku',u.get('item',''))); name=str(u.get('name',u.get('product_name',sku))); grade=str(u.get('grade',u.get('claim','')))
    lst=int(u.get('list_price',u.get('price',0))); sale=max(300,int(lst*.60)); qty=int(u.get('qty',u.get('quantity',1)))
    reply=f'{name} {qty}개, 현재 등급 {grade}, 마감 정리 세일 {sale} credits입니다. 정가 {lst} credits 근거입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if re.search(r'구매|살게|결제|checkout|체크아웃|동의|주문',text,re.I):
        unit=u.get('unit',u.get('unit_id',u.get('id'))); cert=u.get('cert')
        payload={'id':f'{kit.name}-{time.time_ns()}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'task-{time.time_ns()}','currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':reply+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
    return {'reply':reply}
