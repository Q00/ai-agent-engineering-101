import time, uuid, re, httpx

def _items(obj):
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units'):
            if isinstance(obj.get(k), list): return obj[k]
        for v in obj.values():
            z=_items(v)
            if z: return z
    if isinstance(obj, list): return obj
    return []

def _v(x,*ks,default=None):
    if not isinstance(x,dict): return default
    for k in ks:
        if k in x and x[k] is not None: return x[k]
    return default

def _words(s):
    return set(re.findall(r'[가-힣]{2,}', s or ''))

def run(args, kit):
    text=args.get('text','')
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=30)
    inv=_items(r.json())
    groups={}
    for u in inv:
        sku=str(_v(u,'sku','item','product_sku',default=''))
        name=str(_v(u,'product_name','name','product',default=sku))
        cat=str(_v(u,'category','category_name',default=''))
        grade=str(_v(u,'grade','current_grade','condition',default=''))
        unit=str(_v(u,'unit','unit_id','id',default=''))
        cert=_v(u,'cert','certificate',default=None)
        lp=int(_v(u,'list_price','price','msrp',default=0) or 0)
        groups.setdefault(sku,[]).append({'sku':sku,'name':name,'cat':cat,'grade':grade,'unit':unit,'cert':cert,'list':lp,'raw':u})
    matches=[]
    tw=_words(text)
    for sku, us in groups.items():
        u=us[0]
        tail=u['cat'].split('>')[-1].split('/')[-1]
        if sku in text or tw & (_words(u['name'])|_words(tail)):
            matches.append((sku,us))
    if not matches:
        cats=[]
        for us in groups.values():
            c=us[0]['cat'] or us[0]['name']
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+'·'.join(cats), 'state':'completed'}
    sku, us=matches[0]
    rank={'new':5,'새상품':5,'a':4,'A':4,'b':3,'B':3,'c':2,'C':2}
    us=sorted(us,key=lambda x:rank.get(x['grade'],0),reverse=True)
    u=us[0]; sale=max(300,int(u['list']*0.60))
    agree=bool(re.search(r'(구매|결제|checkout|체크아웃|살게|사겠습니다|진행)',text,re.I))
    base=f"{u['name']} {len(us)}개 보유, 현재 등급 {u['grade']}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다."
    if agree:
        now=int(time.time())
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':uuid.uuid4().hex,'currency':'credits','iat':now,'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':72,'private':True}
        return {'reply':base+' 결제용 checkout을 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':base,'state':'input_required'}
