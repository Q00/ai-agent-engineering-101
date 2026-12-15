import json,time,re

def run(args,kit):
    text=str(args.get('text',''))
    r=kit.http.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
    inv=r.json()
    rows=inv.get('inventory',inv if isinstance(inv,list) else [])
    if isinstance(rows,dict): rows=rows.get('items',[])
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return None
    matches=[]
    for x in rows:
        qty=int(val(x,'qty','quantity','count') or 0)
        if qty<=0: continue
        sku=str(val(x,'sku','item') or '')
        name=str(val(x,'name','product_name','product') or '')
        cat=str(val(x,'category','category_name') or '')
        tail=cat.split('>')[-1].strip()
        words=set(re.findall(r'[가-힣]{2,}',name+' '+tail))
        if sku and sku in text or any(w in text for w in words): matches.append(x)
    if not matches:
        cats=[]
        for x in rows:
            if int(val(x,'qty','quantity','count') or 0)>0: cats.append(str(val(x,'category','category_name') or val(x,'name','product_name') or '상품'))
        return {'reply':'현재 보유 카테고리: '+' · '.join(dict.fromkeys(cats)),'state':'completed'}
    x=matches[0]
    sku=str(val(x,'sku','item')); name=str(val(x,'name','product_name','product') or sku)
    units=val(x,'units','stock','items') or []
    if isinstance(units,dict): units=[units]
    units=sorted(units,key=lambda u: {'A':0,'B':1,'C':2}.get(str(val(u,'grade','claim') or ''),9))
    u=units[0] if units else x
    grade=str(val(u,'grade','claim') or val(x,'grade','claim') or '미상')
    listp=int(val(x,'list_price','price','listPrice') or 0); sale=max(300,(listp*60)//100)
    reply=f'{name} {int(val(x,"qty","quantity","count") or len(units))}개, 현재 등급 {grade}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=bool(re.search(r'구매|살게|주문|결제|checkout|체크아웃|동의|사겠습니다',text,re.I))
    if not agree:return {'reply':reply,'state':'input_required'}
    uid=str(val(u,'unit','unit_id','id') or '')
    payload={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':uid,'cert':val(u,'cert') if val(u,'cert') is not None else '','claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
