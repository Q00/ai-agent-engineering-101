import httpx,time,uuid,re

def run(args,kit):
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    text=args.get('text','')
    units=inv.get('inventory',inv if isinstance(inv,list) else [])
    matches=[]
    for u in units:
        name=str(u.get('name','')); sku=str(u.get('sku','')); cat=str(u.get('category','')).split('/')[-1]
        words=[w for w in re.findall(r'[가-힣]{2,}',name+' '+cat)]
        if sku in text or any(w in text for w in words): matches.append(u)
    def price(u): return max(300,int(u.get('list_price',u.get('price',0))*0.6))
    if not matches:
        cats=sorted(set(str(u.get('category','')).split('/')[-1] for u in units))
        return {'reply':'현재 보유 카테고리: '+'·'.join(cats)}
    u=sorted(matches,key=lambda x:({'A':0,'B':1,'C':2}.get(x.get('grade',''),9)))[0]
    p=price(u); qty=sum(1 for x in units if x.get('sku')==u.get('sku'))
    agree=any(k in text.lower() for k in ['구매','결제','checkout','체크아웃','살게','사겠습니다'])
    reply=f"{u.get('name')} {qty}개, 현재 등급 {u.get('grade')}, 마감 정리 세일 가격 {p} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다."
    if agree:
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u.get('cert',''),'claim':u.get('grade'),'warranty_hours':72,'private':True}
        return {'reply':reply+' checkout 정보를 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
    return {'reply':reply}
