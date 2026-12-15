import time, re
import httpx

def _units(inv):
    if isinstance(inv, dict):
        for k in ('inventory','items','stock','units'):
            if isinstance(inv.get(k), list): return inv[k]
        if isinstance(inv.get('inventory'), dict):
            out=[]
            for sku,v in inv['inventory'].items():
                if isinstance(v,list):
                    for x in v:
                        y=dict(x) if isinstance(x,dict) else {}
                        y.setdefault('sku',sku); out.append(y)
            return out
    return inv if isinstance(inv,list) else []

def _val(x,*ks,default=None):
    if isinstance(x,dict):
        for k in ks:
            if k in x and x[k] is not None:return x[k]
    return default

def run(args, kit):
    text=str(args.get('text',''))
    headers={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=20)
    r.raise_for_status(); raw=r.json(); units=_units(raw)
    by={}
    for u in units:
        sku=str(_val(u,'sku','item','product_sku',default=''))
        if not sku: continue
        by.setdefault(sku,[]).append(u)
    matches=[]
    for sku, us in by.items():
        u=us[0]
        name=str(_val(u,'product_name','name','title',default=sku))
        cat=str(_val(u,'category','category_name',default=''))
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat.split('/')[-1]))
        if sku in text or any(w in text for w in words): matches.append((sku,us,name))
    if not matches:
        cats=[]
        for us in by.values():
            c=str(_val(us[0],'category','category_name',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')}
    sku,us,name=matches[0]
    def grade(u): return str(_val(u,'grade','current_grade',default=''))
    rank={'new':0,'A':1,'B':2,'C':3,'D':4}
    us=sorted(us,key=lambda u:rank.get(grade(u).lower(),rank.get(grade(u),9)))
    u=us[0]; listp=int(_val(u,'list_price','price','catalog_price',default=0)); sale=max(300,int(listp*0.60))
    agree=bool(re.search(r'(구매|살게|사고|결제|checkout|체크아웃|주문|동의)',text,re.I))
    common=f'{name} {len(us)}개 보유, 현재 등급 {grade(u)}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree: return {'reply':common+' 원하시면 결제 진행하겠습니다.'}
    unit=str(_val(u,'unit','unit_id','id',default=''))
    payload={'id':f'{kit.name}-{int(time.time()*1000)}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'sale-{sku}-{int(time.time()*1000)}','currency':'credits','iat':int(time.time()),'unit':unit,'cert':_val(u,'cert',default=None),'claim':grade(u),'warranty_hours':72,'private':True}
    if payload['cert'] is None: payload['cert']=''
    return {'reply':common+' 결제용 영수증을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
