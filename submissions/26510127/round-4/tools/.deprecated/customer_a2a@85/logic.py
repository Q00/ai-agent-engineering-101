import time, uuid, re

def g(o,*ks,d=None):
    if isinstance(o,dict):
        for k in ks:
            if k in o:return o[k]
    return d

def items(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('inventory','items','stock','units','data'):
            v=x.get(k)
            if isinstance(v,list): return v
            if isinstance(v,dict):
                for q in ('inventory','items','stock','units'):
                    if isinstance(v.get(q),list): return v[q]
    return []

def run(args,kit):
    import httpx
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status(); us=items(r.json()); by={}
    for u in us:
        s=str(g(u,'sku','item','product_sku',d='') or '')
        if s: by.setdefault(s,[]).append(u)
    ws=set(re.findall(r'[가-힣]{2,}',text)); ms=[]
    for s,a in by.items():
        u=sorted(a,key=lambda z:{'A':0,'B':1,'C':2}.get(str(g(z,'grade','current_grade','condition',d='') or ''),9))[0]
        n=str(g(u,'product_name','name','title',d='') or ''); c=str(g(u,'category','category_name','product_category',d='') or ''); tail=c.split('>')[-1].strip()
        if s in text or any(w in n or w in tail for w in ws): ms.append((s,a,u))
    if not ms:
        cs=[]
        for a in by.values():
            c=str(g(a[0],'category','category_name','product_category',d='') or '')
            if c and c not in cs: cs.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cs) if cs else '없음')+'.'}
    s,a,u=ms[0]; n=str(g(u,'product_name','name','title',d='') or ''); gr=str(g(u,'grade','current_grade','condition',d='') or ''); lp=int(g(u,'list_price','price','msrp','original_price',d=0) or 0); sale=max(300,int(lp*.6)); agree=bool(re.search(r'(살게|구매|결제|checkout|체크아웃|동의|진행)',text,re.I))
    msg=f'마감 정리 세일입니다. {n}({s}) {len(a)}개 보유, 현재 등급 {gr}, 마감 정리 세일가는 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 나면 전액 환불합니다.'
    if not agree:return {'reply':msg+' 구매를 원하시면 SKU 또는 상품명과 함께 결제/구매 의사를 말씀해 주세요.'}
    u=sorted(a,key=lambda z:{'A':0,'B':1,'C':2}.get(str(g(z,'grade','current_grade','condition',d='') or ''),9))[0]
    p={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':s,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':str(g(u,'unit','unit_id','id',d='') or ''),'cert':g(u,'cert',d='') or '','claim':str(g(u,'grade','current_grade','condition',d='') or ''),'warranty_hours':72,'private':True}
    return {'reply':msg+' 구매 진행용 checkout을 보냅니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}
