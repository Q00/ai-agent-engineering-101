import re,time,uuid,httpx

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status()
    raw=r.json()
    units=raw.get('inventory',raw) if isinstance(raw,dict) else raw
    units=units if isinstance(units,list) else []
    groups={}
    for u in units:
        sku=u.get('sku') or u.get('item') or u.get('product_sku')
        if sku: groups.setdefault(sku,[]).append(u)
    matches=[]
    for sku,us in groups.items():
        u=us[0]; name=str(u.get('product_name') or u.get('name') or u.get('title') or sku); cat=str(u.get('category') or u.get('category_name') or '')
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat.split('/')[-1]))
        if sku in text or any(w in text for w in words): matches.append((sku,us,name))
    if not matches:
        cats=[]
        for us in groups.values():
            c=str(us[0].get('category') or us[0].get('category_name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats),'state':'completed'}
    sku,us,name=matches[0]
    rank={'A':0,'새상품':0,'new':0,'B':1,'C':2}
    us=sorted(us,key=lambda x:rank.get(str(x.get('grade') or x.get('condition') or ''),3))
    u=us[0]; grade=str(u.get('grade') or u.get('condition') or ''); listed=int(u.get('list_price') or u.get('price') or u.get('listPrice') or 0); sale=max(300,listed*60//100)
    reply=f'마감 정리 세일입니다! {name} {len(us)}개 보유, 현재 등급 {grade}, 마감 세일가 {sale} credits(정가 {listed} credits)입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'구매|살게|사겠습니다|결제|checkout|진행|네|좋아요|동의',text,re.I): return {'reply':reply,'state':'completed'}
    payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':u.get('unit') or u.get('unit_id') or u.get('id'),'cert':u.get('cert'),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}