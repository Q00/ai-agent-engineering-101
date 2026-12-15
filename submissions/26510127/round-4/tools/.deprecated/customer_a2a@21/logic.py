import json,re,time,uuid
import httpx

def val(x,ks,d=None):
    if isinstance(x,dict):
        for k in ks:
            if x.get(k) is not None:return x[k]
    return d

def flatten(x):
    if isinstance(x,list):
        out=[]
        for y in x: out+=flatten(y)
        return out
    if isinstance(x,dict):
        if val(x,['sku','SKU','item']): return [x]
        out=[]
        for y in x.values(): out+=flatten(y)
        return out
    return []

def run(args,kit):
    r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    try:o=r.json()
    except Exception:o=json.loads(r.text)
    units=flatten(o); text=str(args.get('text') or '')
    hits=[]
    for u in units:
        sku=str(val(u,['sku','SKU','item']))
        name=str(val(u,['product_name','productName','product','name','title'],''))
        cat=str(val(u,['category','category_name','categoryName'],'')); tail=re.split(r'[>/]',cat)[-1]
        terms=[sku]+re.findall(r'[가-힣]{2,}',name+' '+tail)
        if any(t and t in text for t in terms):hits.append(u)
    if not hits:
        cs=[]
        for u in units:
            c=str(val(u,['category','category_name','categoryName'],''))
            if c and c not in cs:cs.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cs) if cs else '없음')}
    sku=str(val(hits[0],['sku','SKU','item'])); same=[u for u in units if str(val(u,['sku','SKU','item']))==sku]
    def rk(u):return {'new':0,'a':0,'새상품':0,'excellent':1,'b':1,'good':2,'c':2}.get(str(val(u,['grade','current_grade','condition'],'')).lower(),3)
    u=sorted(same,key=rk)[0]; lp=int(val(u,['list_price','listPrice','price','msrp'],0)); price=max(300,lp*60//100)
    name=str(val(u,['product_name','productName','product','name','title'],sku)); grade=str(val(u,['grade','current_grade','condition'],'미지정'))
    msg=f'마감 정리 세일입니다. {name} ({sku}) {len(same)}개, 현재 등급 {grade}, 정가 {lp} credits 기준 판매가 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'구매|결제|checkout|체크아웃|살게|사겠습니다|진행',text,re.I):return {'reply':msg+' 구매하시면 checkout 진행할게요.'}
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':val(u,['unit','unit_id','id']),'cert':val(u,['cert']),'claim':val(u,['grade','current_grade','condition'],'미지정'),'warranty_hours':72,'private':True}
    return {'reply':msg+' 결제용 checkout을 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
