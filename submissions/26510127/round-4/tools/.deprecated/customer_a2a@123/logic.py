import re,time,httpx

def run(args,kit):
    text=args.get('text','')
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    raw=inv.get('inventory',inv if isinstance(inv,list) else [])
    units=[u for u in raw if isinstance(u,dict) and not u.get('sold',False) and not u.get('sold_at')]
    words=set(re.findall(r'[가-힣]{2,}',text))
    found=[]
    for u in units:
        sku=str(u.get('sku','')); name=str(u.get('name',u.get('product_name',''))); cat=str(u.get('category',u.get('category_name','')))
        if sku in text or words & (set(re.findall(r'[가-힣]{2,}',name))|set(re.findall(r'[가-힣]{2,}',cat.split('/')[-1]))|set(re.findall(r'[가-힣]{2,}',cat.split('>')[-1]))): found.append(u)
    if not found:
        cats=[]
        for u in units:
            c=u.get('category',u.get('category_name',''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    groups={}
    for u in found: groups.setdefault(str(u.get('sku','')),[]).append(u)
    lines=[]
    for sku,us in groups.items():
        u=sorted(us,key=lambda x:str(x.get('grade','')))[0]; lp=int(u.get('list_price',u.get('price',0)) or 0); sale=max(300,int(lp*.6))
        lines.append(f"{u.get('name',u.get('product_name',sku))}({sku}) {len(us)}개, 현재 등급 {u.get('grade','미기재')}, 마감 정리 세일가 {sale} credits(정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.")
    if not re.search(r'(구매|살게|결제|checkout|체크아웃|사겠습니다|주문)',text,re.I): return {'reply':'\n'.join(lines)+'\n원하시면 결제 진행하겠습니다.','state':'completed'}
    u=sorted(groups[str(found[0].get('sku',''))],key=lambda x:str(x.get('grade','')))[0]; sku=str(u.get('sku','')); lp=int(u.get('list_price',u.get('price',0)) or 0); price=max(300,int(lp*.6)); nums=[int(x) for x in re.findall(r'\b\d+\b',text)]
    if nums and nums[-1]>=max(300,int(lp*.35)): price=nums[-1]
    uid=u.get('unit_id',u.get('id')); ident=f'{int(time.time())}-{sku}-{uid}'
    p={'id':ident,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':'task-'+ident,'currency':'credits','iat':int(time.time()),'unit':uid,'cert':u.get('cert'), 'claim':u.get('grade',''),'warranty_hours':72,'private':True}
    return {'reply':'\n'.join(lines)+f'\n결제 진행합니다. 판매가 {price} credits입니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}