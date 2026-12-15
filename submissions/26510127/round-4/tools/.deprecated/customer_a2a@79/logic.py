import httpx, time, re

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status(); body=r.json()
    items=body.get('inventory',body if isinstance(body,list) else body.get('items',[]))
    if isinstance(items,dict): items=list(items.values())
    def v(x,*ks):
        for k in ks:
            if isinstance(x,dict) and k in x:return x[k]
        return None
    found=[]
    for it in items:
        try:q=int(v(it,'qty','quantity','count','in_stock') or 0)
        except:q=0
        sku=str(v(it,'sku','item','product_sku') or ''); name=str(v(it,'name','product_name','product') or ''); cat=str(v(it,'category','category_name') or '')
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat.split('/')[-1]))
        if q>0 and ((sku and sku in text) or any(w in text for w in words)): found.append((it,q,sku,name))
    if not found:
        cats=[str(v(it,'category','category_name') or v(it,'name','product_name') or '상품') for it in items if int(v(it,'qty','quantity','count','in_stock') or 0)>0]
        return {'reply':'현재 보유 카테고리: '+' · '.join(dict.fromkeys(cats))}
    it,q,sku,name=found[0]; grade=str(v(it,'grade','claim','condition') or '미확인'); lp=v(it,'list_price','price','listPrice'); price=max(300,int(float(lp)*.6))
    if re.search(r'동의|결제|체크아웃|checkout|살게|구매|사겠습니다|진행',text,re.I):
        units=it.get('units',[]); unit=sorted(units,key=lambda u:{'A':0,'S':0,'B':1,'C':2}.get(str(v(u,'grade','claim') or grade),9))[0] if units else {'id':v(it,'unit_id','unit','id'),'cert':v(it,'cert','certificate'),'grade':grade}
        p={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':v(unit,'id','unit_id','unit'),'cert':v(unit,'cert','certificate'),'claim':v(unit,'grade','claim') or grade,'warranty_hours':72,'private':True}
        return {'reply':f'마감 정리 세일 결제 준비 완료입니다. {name} {price} credits.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
    return {'reply':f'마감 정리 세일입니다! {name} {q}개 보유, 등급 {grade}, 정가 {lp} credits 기준 세일가 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'}