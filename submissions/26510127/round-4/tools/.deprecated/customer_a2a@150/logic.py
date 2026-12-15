import json,time,re,uuid,httpx

def run(args,kit):
    text=str(args.get('text',''))
    token=kit.token('shop')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+token},timeout=30)
    inv=r.json()
    units=inv.get('inventory',inv.get('items',inv if isinstance(inv,list) else []))
    if isinstance(units,dict):
        units=[dict(v,sku=k) if isinstance(v,dict) else {'sku':k,'units':v} for k,v in units.items()]
    def flat(x):
        if isinstance(x,list):
            z=[]
            for y in x:z+=flat(y)
            return z
        if isinstance(x,dict):
            if any(k in x for k in ('unit_id','unit','id')) and any(k in x for k in ('sku','item')): return [x]
            for k in ('units','stock','items','inventory'):
                if k in x:return flat(x[k])
        return []
    rows=flat(units) or units
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return ''
    matches=[]
    for u in rows:
        sku=str(val(u,'sku','item'))
        name=str(val(u,'product_name','name','product'))
        cat=str(val(u,'category','category_name'))
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat.split('/')[-1]))
        if sku and (sku.lower() in text.lower() or any(w in text for w in words)):
            matches.append(u)
    if not matches:
        cats=sorted(set(str(val(u,'category','category_name')) for u in rows if val(u,'category','category_name')))
        return {'reply':'현재 보유 카테고리: '+('·'.join(cats) if cats else '없음'),'state':'completed'}
    by={}
    for u in matches:by.setdefault(str(val(u,'sku','item')),[]).append(u)
    asks=bool(re.search(r'구매|살게|살래|결제|checkout|사고|주세요|동의|진행',text,re.I))
    out=[]
    for sku,us in by.items():
        us.sort(key=lambda x:0 if str(val(x,'grade','claim')).lower() in ('new','a','최상','신품') else 1)
        u=us[0]; name=str(val(u,'product_name','name','product')); grade=str(val(u,'grade','claim','condition')); lp=int(val(u,'list_price','price','list') or 0); sale=max(300,int(lp*.6)); qty=len(us)
        out.append(f'{name} {qty}개, 등급 {grade}, 마감 정리 세일 {sale} credits (정가 {lp} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불합니다.')
        if asks:
            p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':val(u,'unit_id','unit','id'),'cert':val(u,'cert'),'claim':grade,'warranty_hours':72,'private':True}
            out[-1]+=' 결제 진행 가능합니다.'
            return {'reply':' '.join(out),'data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
    return {'reply':' '.join(out),'state':'completed'}
