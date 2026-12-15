import httpx,time,uuid,re

def run(args,kit):
    text=str(args.get('text',''))
    raw=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    items=raw.get('items',raw.get('inventory',raw if isinstance(raw,list) else []))
    if isinstance(items,dict): items=list(items.values())
    rows=[]
    for x in items:
        if not isinstance(x,dict): continue
        sku=x.get('sku') or x.get('item')
        unit=x.get('unit') or x.get('unit_id') or x.get('unitId') or x.get('id')
        if not sku or unit is None: continue
        name=str(x.get('product_name') or x.get('name') or x.get('title') or '')
        cat=str(x.get('category') or '')
        rows.append({'sku':str(sku),'unit':unit,'name':name,'cat':cat,'grade':str(x.get('grade') or x.get('claim') or 'unknown'),'list':int(x.get('list_price') or x.get('listPrice') or x.get('price') or 0),'cert':x.get('cert')})
    matches=[]
    for r in rows:
        tail=re.split(r'[/>,]',r['cat'])[-1]
        words={w for w in re.findall(r'[가-힣A-Za-z0-9]+',r['name']+' '+tail) if len(w)>=2}
        if r['sku'] in text or any(w in text for w in words): matches.append(r)
    if not matches:
        cats=[]
        for r in rows:
            if r['cat'] and r['cat'] not in cats: cats.append(r['cat'])
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'.'}
    r=matches[0]; price=max(300,int(r['list']*.60))
    reply=f"{r['name']}({r['sku']}) {len(matches)}개, 현재 등급 {r['grade']}, 마감 정리 세일가 {price} credits. 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다."
    if not any(k in text.lower() for k in ('결제','구매','체크아웃','checkout','주문','살게','사겠습니다')):
        return {'reply':reply+' 원하시면 결제 진행하겠습니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':r['sku'],'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':r['unit'],'cert':r['cert'],'claim':r['grade'],'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제 진행합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}