import httpx, time, re, uuid

def run(args, kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status()
    body=r.json()
    inv=body.get('inventory',body) if isinstance(body,dict) else body
    units=inv if isinstance(inv,list) else inv.get('items',inv.get('units',[]))
    if isinstance(units,dict): units=[dict(v,sku=k) if isinstance(v,dict) else {'sku':k,'name':str(v)} for k,v in units.items()]
    def val(u,*ks):
        for k in ks:
            if u.get(k) is not None:return u[k]
        return ''
    def sku(u): return str(val(u,'sku','item','id'))
    def name(u): return str(val(u,'name','product_name','productName','title') or sku(u))
    def cat(u): return str(val(u,'category','category_name','categoryName'))
    def grade(u): return str(val(u,'grade','current_grade','claim') or '미등급')
    def lp(u):
        try:return int(val(u,'list_price','listPrice','price','list'))
        except:return 0
    words=set(re.findall(r'[가-힣]{2,}',text))
    matched=[u for u in units if (sku(u) and sku(u) in text) or any(w in name(u) or w in cat(u).split('>')[-1] or w in cat(u).split('/')[-1] for w in words)]
    if not matched:
        cats=sorted({cat(u) for u in units if cat(u)})
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    u=sorted(matched,key=lambda x:{'A':0,'B':1,'C':2}.get(grade(x)[:1],9))[0]
    list_price=lp(u); sale=max(300,int(list_price*0.60)); floor=max(300,int(list_price*0.35))
    nums=[int(x) for x in re.findall(r'(?<!\\d)(\\d{3,})(?!\\d)',text)]
    offered=next((x for x in nums if floor<=x<=sale),sale)
    count=sum(1 for x in units if sku(x)==sku(u))
    reply=f'{name(u)} {count}개, 현재 등급 {grade(u)}, 정가 {list_price} credits 기준 마감 정리 세일가 {offered} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'(결제|구매|체크아웃|살게|주세요|진행)',text): return {'reply':reply}
    unit_id=val(u,'unit','unit_id','unitId','id')
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku(u),'price':offered,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit_id,'cert':val(u,'cert'),'claim':grade(u),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제 확인했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
