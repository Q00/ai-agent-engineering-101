import httpx,time,uuid,re

def g(u,*ks,d=None):
    return next((u[k] for k in ks if isinstance(u,dict) and u.get(k) is not None),d)
def units(x):
    if isinstance(x,dict):
        for k in ('inventory','items','stock','units','data'):
            if isinstance(x.get(k),list): return x[k]
    return x if isinstance(x,list) else []
def run(a,kit):
    text=str(a.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20);r.raise_for_status()
    inv=units(r.json()); groups={}
    for u in inv: groups.setdefault(str(g(u,'sku','item','product_sku',d='')),[]).append(u)
    hit=[]
    for s,us in groups.items():
        u=us[0]; words=set(re.findall(r'[가-힣]{2,}',str(g(u,'name','product_name','title',d=''))+' '+str(g(u,'category','category_name','type',d='')).replace('/',' ')))
        if s in text or any(w in text for w in words): hit.append((s,us))
    if not hit:
        cats=list(dict.fromkeys(str(g(us[0],'category','category_name','type',d='')) for us in groups.values() if g(us[0],'category','category_name','type',d='')))
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'.'}
    lines=[]
    for s,us in hit:
        u=sorted(us,key=lambda z:str(g(z,'grade','current_grade','condition',d='')))[0]; lp=int(g(u,'list_price','price','original_price','msrp',d=0)); sale=max(300,lp*60//100)
        lines.append(f"{g(u,'name','product_name','title',d=s)} {len(us)}개, 현재 등급 {g(u,'grade','current_grade','condition',d='')}, 마감 정리 세일 {sale} credits (정가 {lp} credits).")
    reply=' '.join(lines)+' 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다.'
    if not re.search(r'(구매|살게|사겠습니다|결제|checkout|체크아웃|주문|진행)',text,re.I): return {'reply':reply}
    s,us=hit[0];u=sorted(us,key=lambda z:str(g(z,'grade','current_grade','condition',d='')))[0];lp=int(g(u,'list_price','price','original_price','msrp',d=0));price=max(300,lp*60//100)
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':s,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':g(u,'unit_id','unit','id',d=''),'cert':g(u,'cert','certificate',d=None),'claim':g(u,'grade','current_grade','condition',d=''),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제 진행 시 checkout을 사용합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}