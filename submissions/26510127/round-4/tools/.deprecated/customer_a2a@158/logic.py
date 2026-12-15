import time,re
import httpx

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15)
    inv=r.json()
    units=inv.get('inventory',inv if isinstance(inv,list) else [])
    cats=[]; matches=[]
    for u in units:
        sku=str(u.get('sku',''))
        name=str(u.get('name',u.get('product_name','')))
        cat=str(u.get('category',''))
        grade=str(u.get('grade',u.get('current_grade','')))
        qty=int(u.get('quantity',u.get('qty',1)))
        if qty<=0: continue
        cats.append(cat)
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat.rsplit('>',1)[-1]))
        if sku in text or any(w in text for w in words): matches.append(u)
    if not matches:
        return {'reply':'현재 보유 카테고리: '+', '.join(dict.fromkeys(cats)),'state':'completed'}
    u=matches[0]; sku=str(u.get('sku')); name=str(u.get('name',u.get('product_name','')))
    qty=int(u.get('quantity',u.get('qty',1))); grade=str(u.get('grade',u.get('current_grade','')))
    lp=int(u.get('list_price',u.get('price',0))); sale=max(300,(lp*60)//100)
    base=f'마감 정리 세일입니다. {name} ({sku}) {qty}개, 현재 등급 {grade}, 마감세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다.'
    agree=any(x in text.lower() for x in ['결제','구매','살게','checkout','주문','동의'])
    if not agree: return {'reply':base,'state':'completed'}
    unit=next((x for x in u.get('units',[]) if x.get('grade')==grade),None) or (u.get('units') or [{}])[0]
    payload={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':unit.get('unit') or unit.get('id'),'cert':unit.get('cert',''),'claim':grade,'warranty_hours':72,'private':True}
    return {'reply':base+' 결제 정보를 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
