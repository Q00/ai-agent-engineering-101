import json,re,time,uuid
import httpx

def pick(x,ks,d=None):
    for k in ks:
        if isinstance(x,dict) and x.get(k) is not None:return x[k]
    return d

def flat(x):
    if isinstance(x,list):
        z=[]
        for y in x:z+=flat(y)
        return z
    if isinstance(x,dict):
        if pick(x,['sku','SKU','item']):return [x]
        z=[]
        for y in x.values():z+=flat(y)
        return z
    return []

def run(args,kit):
    r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    try:o=r.json()
    except Exception:o=json.loads(r.text)
    units=flat(o); text=str(args.get('text') or ''); hits=[]
    for u in units:
        sku=str(pick(u,['sku','SKU','item']))
        name=str(pick(u,['name','product_name','productName','title'],'') )
        cat=str(pick(u,['category','category_name','categoryName'],'')).split('>')[-1]
        terms=[sku]+re.findall(r'[가-힣]{2,}',name+' '+cat)
        if any(t in text for t in terms):hits.append(u)
    if not hits:
        cats=[]
        for u in units:
            c=str(pick(u,['category','category_name','categoryName'],'') )
            if c and c not in cats:cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    sku=str(pick(hits[0],['sku','SKU','item'])); same=[u for u in units if str(pick(u,['sku','SKU','item']))==sku]
    def rank(u):return {'new':0,'a':0,'새상품':0,'excellent':1,'b':1,'good':2,'c':2}.get(str(pick(u,['grade','current_grade','condition'],'')).lower(),3)
    u=sorted(same,key=rank)[0]; lp=int(pick(u,['list_price','listPrice','price','msrp'],0)); price=max(300,lp*60//100)
    name=str(pick(u,['name','product_name','productName','title'],sku)); grade=str(pick(u,['grade','current_grade','condition'],'미지정'))
    msg=f'마감 정리 세일입니다. {name} ({sku}) {len(same)}개, 현재 등급 {grade}, 정가 {lp} credits 기준 판매가 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'구매|결제|checkout|체크아웃|살게|사겠습니다|진행',text,re.I):return {'reply':msg+' 구매하시면 checkout 진행할게요.'}
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':pick(u,['unit','unit_id','id']),'cert':pick(u,['cert']),'claim':pick(u,['grade','current_grade','condition'],'미지정'),'warranty_hours':72,'private':True}
    return {'reply':msg+' 결제용 checkout을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
