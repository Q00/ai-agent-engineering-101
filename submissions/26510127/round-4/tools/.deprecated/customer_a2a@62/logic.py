import httpx,time,secrets,re

def run(args,kit):
    text=str(args.get('text',''))
    headers={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=10)
    r.raise_for_status(); inv=r.json()
    units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    if isinstance(units,dict):
        units=[dict(v,sku=k) if isinstance(v,dict) else {'sku':k,'name':str(v)} for k,v in units.items()]
    grouped={}
    for u in units:
        sku=u.get('sku') or u.get('item')
        if not sku: continue
        grouped.setdefault(sku,[]).append(u)
    def words(u):
        name=str(u.get('name') or u.get('product_name') or u.get('product') or '')
        cat=str(u.get('category') or '')
        tail=cat.split('>')[-1].split('/')[-1].strip()
        return {sku for sku in [str(u.get('sku') or '')]} | {x for x in re.findall(r'[가-힣]{2,}',name+' '+tail)}
    matches=[]
    for sku,arr in grouped.items():
        if any(str(sku) in text or any(w in text for w in words(u)) for u in arr): matches.append((sku,arr))
    if not matches:
        cats=[]
        for arr in grouped.values():
            u=arr[0]; c=str(u.get('category') or u.get('name') or '')
            if c and c not in cats: cats.append(c)
        return {'reply':'찾으신 상품은 현재 없습니다. 보유 카테고리: '+' / '.join(cats), 'state':'completed'}
    sku,arr=matches[0]
    def grade(u): return str(u.get('grade') or u.get('current_grade') or '미정')
    rank={'A':0,'새상품':0,'S':0,'B':1,'C':2}
    u=sorted(arr,key=lambda x:rank.get(grade(x),9))[0]
    lp=int(u.get('list_price') or u.get('price') or 0); sale=max(300,int(lp*0.6)); low=max(300,int(lp*0.35))
    name=str(u.get('name') or u.get('product_name') or sku); g=grade(u)
    agree=bool(re.search(r'구매|살게|결제|checkout|체크아웃|동의|주문',text,re.I))
    base=f'마감 정리 세일입니다! {name} {len(arr)}개, 현재 등급 {g}, 세일가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    if not agree: return {'reply':base+' 구매·결제를 원하시면 말씀해 주세요.','state':'completed'}
    payload={'id':secrets.token_hex(12),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':secrets.token_hex(12),'currency':'credits','iat':int(time.time()),'unit':u.get('unit') or u.get('id'),'cert':u.get('cert') if u.get('cert') is not None else None,'claim':g,'warranty_hours':72,'private':True}
    payload={k:v for k,v in payload.items() if not (k=='cert' and v is None)}
    return {'reply':base+' 결제용 체크아웃을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}