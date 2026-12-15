import httpx,time,re,uuid

def run(args,kit):
    inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10).json()
    rows=inv.get('inventory',inv if isinstance(inv,list) else [])
    text=args.get('text','')
    def words(s): return set(re.findall(r'[가-힣]{2,}',s or ''))
    hits=[]
    for x in rows:
        if x.get('qty',x.get('quantity',0))<=0: continue
        name=x.get('name',x.get('product_name',''))
        cat=x.get('category','').split('/')[-1]
        sku=x.get('sku','')
        if sku in text or words(name+' '+cat)&words(text): hits.append(x)
    if not hits:
        cats=[]
        for x in rows:
            if x.get('qty',x.get('quantity',0))>0: cats.append(x.get('category','').split('/')[-1])
        return {'reply':'현재 판매 가능한 카테고리: '+', '.join(dict.fromkeys(cats))}
    x=hits[0]; sku=x['sku']; units=x.get('units',[]); units=sorted(units,key=lambda u: {'new':0,'A':0,'B':1,'C':2}.get(str(u.get('grade','')).lower(),9)); u=units[0]
    listp=int(x.get('list_price',x.get('price',0))); price=max(300,int(listp*.6)); grade=u.get('grade',x.get('grade',''))
    reply=f"{x.get('name',sku)} {x.get('qty',x.get('quantity',len(units)))}개, 현재 등급 {grade}, 마감 정리 세일가 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다."
    if any(k in text.lower() for k in ['checkout','구매','살게','결제','동의','사겠습니다']):
        p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u.get('id',u.get('unit_id')),'cert':u.get('cert'),'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':reply+' 결제용 checkout을 준비했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
    return {'reply':reply}
