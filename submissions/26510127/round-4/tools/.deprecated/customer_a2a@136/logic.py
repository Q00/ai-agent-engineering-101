import httpx,time,re

def get(x,*keys,default=''):
    if isinstance(x,dict):
        for k in keys:
            if k in x:return x[k]
    return default

def walk(x):
    if isinstance(x,list):
        for y in x:yield from walk(y)
    elif isinstance(x,dict):
        if get(x,'sku','item','product_sku',default=None) is not None and get(x,'unit','unit_id','id',default=None) is not None: yield x
        else:
            for y in x.values():yield from walk(y)

def run(args,kit):
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status()
    stock=list(walk(r.json())); msg=str(args.get('text','')); low=msg.lower(); found=[]
    for u in stock:
        sku=str(get(u,'sku','item','product_sku')); name=str(get(u,'name','product_name','title',default=sku)); cat=str(get(u,'category','category_name')); tail=re.split(r'[>/|,·]',cat)[-1]
        terms=[sku.lower()]+re.findall(r'[가-힣]{2,}',name+' '+tail)
        if any(t in low or t in msg for t in terms): found.append(u)
    if not found:
        cats=[]
        for u in stock:
            c=str(get(u,'category','category_name'))
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'.','state':'completed'}
    groups={}
    for u in found:groups.setdefault(str(get(u,'sku','item','product_sku')),[]).append(u)
    lines=[]
    for sku,arr in groups.items():
        arr.sort(key=lambda z:str(get(z,'grade','current_grade','condition'))); u=arr[0]; name=str(get(u,'name','product_name','title',default=sku)); grade=str(get(u,'grade','current_grade','condition')); lp=int(get(u,'list_price','price','listPrice',default=0)); sp=max(300,int(lp*.6)); lines.append(f'{name} ({sku}) {len(arr)}개, 현재 등급 {grade}, 마감 정리 세일가 {sp} credits (정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.')
    if not re.search(r'결제|구매|주문|살게|사겠습니다|진행|checkout',msg,re.I): return {'reply':'\n'.join(lines),'state':'completed'}
    sku=list(groups)[0]; u=groups[sku][0]; lp=int(get(u,'list_price','price','listPrice',default=0)); now=int(time.time()); payload={'id':f'{kit.name}-{now}-{sku}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':max(300,int(lp*.6)),'task':f'{kit.name}-{now}-{sku}-task','currency':'credits','iat':now,'unit':get(u,'unit','unit_id','id'),'cert':get(u,'cert'),'claim':get(u,'grade','current_grade','condition'),'warranty_hours':72,'private':True}; jwt=kit.sign_jwt(payload,'shop'); return {'reply':f'{sku} 마감 정리 세일 결제 가능합니다. 고장 시 전액 환불합니다.','data':{'checkout_jwt':jwt},'state':'completed'}