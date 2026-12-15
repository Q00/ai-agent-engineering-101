import httpx,time,re

def run(args,kit):
    msg=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    raw=r.json()
    inv=raw.get('inventory',raw.get('items',raw)) if isinstance(raw,dict) else raw
    if isinstance(inv,dict): inv=inv.get('items',inv.get('inventory',[]))
    rows=[]
    for u in inv or []:
        if not isinstance(u,dict): continue
        def pick(*ks):
            for k in ks:
                if u.get(k) is not None:return u[k]
        sku=pick('sku','item'); name=pick('name','product_name','product'); cat=str(pick('category','category_name') or '')
        if not sku or not name: continue
        qty=int(pick('qty','quantity','count') or 1); grade=str(pick('grade','current_grade') or 'A'); lp=int(pick('list_price','price','msrp') or 0)
        unit=pick('unit','unit_id','id'); cert=u.get('cert')
        rows.append((str(sku),str(name),cat,qty,grade,lp,unit,cert))
    words=set(re.findall(r'[가-힣]{2,}',msg))
    matches=[x for x in rows if x[0] in msg or any(w in x[1] or w in x[2].split('/')[-1] for w in words)]
    if not matches:
        cats=' · '.join(dict.fromkeys(x[2].split('/')[-1] for x in rows if x[2])) or '현재 재고 없음'
        return {'reply':'현재 보유 카테고리: '+cats,'state':'completed'}
    x=matches[0]; sale=max(300,int(x[5]*0.6))
    reply=f'마감 정리 세일입니다! {x[1]} {x[3]}개, 현재 등급 {x[4]}, 마감 세일가 {sale} credits (정가 {x[5]} credits)입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=any(k in msg for k in ('결제','checkout','구매','살게','사겠습니다','진행','동의','네'))
    if not agree:return {'reply':reply+' 구매·결제를 원하시면 말씀해 주세요.','state':'input_required'}
    now=int(time.time()*1000)
    p={'id':f'{kit.name}-{x[0]}-{now}','shop':kit.name,'shop_url':kit.shop_url,'item':x[0],'price':sale,'task':f'sale-{x[0]}-{now}','currency':'credits','iat':int(time.time()),'unit':x[6],'claim':x[4],'warranty_hours':72,'private':True}
    if x[7] is not None:p['cert']=x[7]
    return {'reply':reply+' checkout을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
