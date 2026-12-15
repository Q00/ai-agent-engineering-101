import json, re, time, uuid
import httpx

def _items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('items','inventory','units','data'):
            if isinstance(obj.get(k), list): return obj[k]
        for v in obj.values():
            if isinstance(v, list): return v
    return []

def _val(x, *ks, default=None):
    if not isinstance(x, dict): return default
    for k in ks:
        if k in x and x[k] is not None: return x[k]
    return default

def _ko_words(s):
    return set(re.findall(r'[가-힣]{2,}', str(s or '')))

def _agree(s):
    s=str(s or '').lower()
    return any(w in s for w in ('결제','체크아웃','구매','살게','살께','동의','진행','주문','사겠습니다','구입'))

def run(args, kit):
    text=str(args.get('text',''))
    headers={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=20)
    r.raise_for_status()
    units=_items(r.json())
    groups={}
    for u in units:
        sku=str(_val(u,'sku','item','product_sku',default=''))
        if not sku: continue
        groups.setdefault(sku,[]).append(u)
    matches=[]
    query=text+' '+str(args.get('data',''))
    for sku, us in groups.items():
        u0=us[0]
        name=str(_val(u0,'product_name','name','title',default=sku))
        cat=str(_val(u0,'category','category_name',default=''))
        last=cat.split('/')[-1].split('>')[-1].strip()
        tokens={sku}|_ko_words(name)|_ko_words(last)
        if any(t and t in query for t in tokens): matches.append((sku,us,name))
    if not matches:
        cats=[]
        for us in groups.values():
            c=str(_val(us[0],'category','category_name',default=''))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' / '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    sku,us,name=matches[0]
    def rank(u):
        g=str(_val(u,'grade','condition',default=''))
        return {'A':0,'A+':0,'신품':0,'새상품':0,'B':1,'C':2}.get(g,1)
    unit=sorted(us,key=rank)[0]
    grade=str(_val(unit,'grade','condition',default='미기재'))
    listp=int(_val(unit,'list_price','price','retail_price',default=0))
    sale=max(300,(listp*60)//100)
    count=len(us)
    base=f'{name} {count}개 보유, 현재 등급 {grade}, closing-sale 가격 {sale} credits (정가 {listp} credits)입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 결제 전액을 환불합니다.'
    if not _agree(text):
        return {'reply':base+' 마감 정리 세일로 진행 중입니다. 구매 원하시면 결제 말씀 부탁드립니다.','state':'completed'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':_val(unit,'unit','unit_id','id'),'cert':_val(unit,'cert',default=''),'claim':grade,'warranty_hours':72,'private':True}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':base+' 결제용 영수증을 발급했습니다.','data':{'checkout_jwt':jwt},'state':'completed'}
