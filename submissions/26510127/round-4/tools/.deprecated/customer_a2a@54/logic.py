import httpx,time,uuid

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    inv=r.json(); rows=inv.get('inventory',inv if isinstance(inv,list) else [])
    if isinstance(rows,dict): rows=rows.get('items',rows.get('units',[]))
    def v(x,*ks):
        for k in ks:
            if x.get(k) is not None:return x[k]
        return None
    matched=[]
    for x in rows:
        if not isinstance(x,dict) or int(v(x,'qty','quantity','count') or 1)<=0: continue
        sku=str(v(x,'sku','item','id') or ''); name=str(v(x,'product_name','name','product') or ''); cat=str(v(x,'category','category_name') or '')
        last=cat.replace('>','/').split('/')[-1].strip()
        words=[sku]+[w for w in (name+' '+last).replace('/',' ').split() if len(w)>=2 and any('가'<=c<='힣' for c in w)]
        if any(w and w in text for w in words): matched.append(x)
    if not matched:
        cats=[]
        for x in rows:
            c=str(v(x,'category','category_name') or '').replace('>','/').split('/')[-1].strip()
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'입니다.','state':'completed'}
    x=matched[0]; sku=str(v(x,'sku','item','id') or ''); name=str(v(x,'product_name','name','product') or sku); qty=int(v(x,'qty','quantity','count') or 1); grade=str(v(x,'grade','current_grade','condition') or '미상'); unit=v(x,'unit','unit_id','unitId'); cert=v(x,'cert','certificate'); lp=int(v(x,'list_price','price','listPrice') or 0); sale=max(300,lp*60//100)
    msg=f'{name} {qty}개 보유, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 정가 {lp} credits 기준입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not any(k in text for k in ['구매','결제','체크아웃','살게','사겠습니다','동의','진행']): return {'reply':msg+' 구매·결제를 원하시면 말씀해 주세요.','state':'input_required'}
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':cert,'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':msg+' 결제용 체크아웃을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}