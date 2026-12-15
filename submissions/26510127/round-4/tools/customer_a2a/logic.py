import time,re,httpx

def g(x,*ks,d=None):
    return next((x[k] for k in ks if isinstance(x,dict) and k in x),d)
def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20).json()
    units=r if isinstance(r,list) else next((r[k] for k in ('inventory','items','stock','units') if isinstance(r,dict) and isinstance(r.get(k),list)),[])
    terms=set(re.findall(r'[가-힣]{2,}',text))
    def ws(v): return set(re.findall(r'[가-힣]{2,}',str(v or '')))
    ms=[u for u in units if (str(g(u,'sku','SKU',d='')) in text or terms & (ws(g(u,'product_name','name','product',d=''))|ws(g(u,'category','category_name',d=''))))]
    if not ms:
        cs=[]
        for u in units:
            c=str(g(u,'category','category_name',d=''))
            if c and c not in cs: cs.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cs) if cs else '없음')}
    sku=str(g(ms[0],'sku','SKU',d='')); same=[u for u in units if str(g(u,'sku','SKU',d=''))==sku]
    rank={'new':3,'A':3,'a':3,'B':2,'b':2,'C':1,'c':1}; same.sort(key=lambda u:rank.get(str(g(u,'grade','condition',d='')),0),reverse=True)
    u=same[0]; name=str(g(u,'product_name','name','product',d=sku)); grade=str(g(u,'grade','condition',d='')); lp=int(g(u,'list_price','price','msrp',d=0) or 0); price=max(300,lp*60//100)
    reply=f'마감 정리 세일입니다! {name} {len(same)}개 보유, 현재 등급 {grade}, closing-sale 가격 {price} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다.'
    if re.search(r'(구매|살게|살께|결제|체크아웃|진행|동의|네|예|확인)',text):
        p={'id':f'{kit.name}-{time.time_ns()}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':f'sale-{time.time_ns()}','currency':'credits','iat':int(time.time()),'unit':str(g(u,'unit','unit_id','id',d='')),'cert':g(u,'cert',d=None),'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':reply+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
    return {'reply':reply}
