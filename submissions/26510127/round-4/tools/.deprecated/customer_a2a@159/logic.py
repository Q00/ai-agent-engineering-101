import time, re, httpx

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status()
    body=r.json()
    rows=body.get('inventory',body if isinstance(body,list) else [])
    if isinstance(rows,dict): rows=rows.get('items',rows.get('units',[]))
    def active(u): return int(u.get('qty',1) or 0)>0 and not u.get('sold') and u.get('status') not in ('sold','out')
    def words(u):
        name=str(u.get('name',u.get('product_name','')))
        cat=str(u.get('category',''))
        return set(re.findall(r'[가-힣]{2,}',name+' '+cat))
    matches=[u for u in rows if active(u) and ((str(u.get('sku',u.get('item',''))) and str(u.get('sku',u.get('item',''))) in text) or any(w in text for w in words(u)))]
    if not matches:
        cats=[]
        for u in rows:
            if not active(u): continue
            c=str(u.get('category',''))
            parts=re.findall(r'[가-힣]{2,}',c)
            for p in parts:
                if p not in cats: cats.append(p)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'입니다.','state':'completed'}
    sku=str(matches[0].get('sku',matches[0].get('item','')))
    same=[u for u in matches if str(u.get('sku',u.get('item','')))==sku]
    unit=sorted(same,key=lambda x:{'A':0,'B':1,'C':2}.get(str(x.get('grade',x.get('current_grade',''))),9))[0]
    name=str(unit.get('name',unit.get('product_name',sku))); grade=str(unit.get('grade',unit.get('current_grade','')))
    qty=sum(int(x.get('qty',1) or 0) for x in same)
    lp=int(unit.get('list_price',unit.get('price',unit.get('msrp',0))) or 0); sale=max(300,int(lp*.60))
    reply=f'마감 정리 세일입니다! {name}({sku}) {qty}개 보유, 현재 등급 {grade}, 마감세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    agree=any(x in text.lower() for x in ['구매','결제','checkout','체크아웃','살게','사겠습니다','주문'])
    if not agree: return {'reply':reply,'state':'input_required'}
    payload={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':unit.get('unit_id',unit.get('id')),'cert':unit.get('cert',''),'claim':unit.get('grade',grade),'warranty_hours':72,'private':True}
    return {'reply':reply,'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
