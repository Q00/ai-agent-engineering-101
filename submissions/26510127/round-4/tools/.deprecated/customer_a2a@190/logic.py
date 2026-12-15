import httpx,time,re

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    r.raise_for_status(); body=r.json()
    units=body.get('inventory',body.get('items',body if isinstance(body,list) else []))
    if isinstance(units,dict): units=units.get('items',[])
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return None
    groups={}
    for u in units:
        sku=str(val(u,'sku','item','product_sku') or '')
        if not sku: continue
        groups.setdefault(sku,[]).append(u)
    matches=[]
    for sku,us in groups.items():
        u=us[0]; name=str(val(u,'product_name','name','title') or '')
        cat=str(val(u,'category','category_name') or '')
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat+' '+sku))
        if sku in text or any(w in text for w in words): matches.append((sku,us,name,cat))
    def price(u):
        p=val(u,'list_price','price','retail_price','msrp'); return int(float(p or 0))
    if not matches:
        cats=sorted({str(val(u,'category','category_name') or '기타') for u in units})
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats),'state':'completed'}
    sku,us,name,cat=matches[0]
    ordered=sorted(us,key=lambda u:{'A':0,'A+':0,'new':0,'B':1,'C':2}.get(str(val(u,'grade','current_grade') or ''),9))
    u=ordered[0]; lp=price(u); sale=max(300,int(lp*0.60)); grade=str(val(u,'grade','current_grade') or '미상'); n=len(us)
    reply=f'✨ 마감 정리 세일입니다! {name} {n}개, 현재 등급 {grade}, 마감세일 가격 {sale} credits입니다. 정가 {lp} credits 기준입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    agree=any(x in text.lower() for x in ['구매','살게','결제','checkout','주문','동의','사겠습니다'])
    if not agree:return {'reply':reply,'state':'input_required'}
    now=int(time.time()); unit=str(val(u,'unit','unit_id','id'))
    payload={'id':f'{kit.name}-{now}-{unit}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'sale-{now}-{sku}-{unit}','currency':'credits','iat':now,'unit':unit,'cert':val(u,'cert') or '','claim':grade,'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제용 checkout을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}