import re,time,uuid,httpx

def items(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('inventory','items','stock','units','data'):
            if isinstance(x.get(k),(list,dict)): return items(x[k])
    return []
def s(x): return '' if x is None else str(x)
def sku(x): return s(x.get('sku') or x.get('SKU') or x.get('item'))
def name(x): return s(x.get('product_name') or x.get('name') or x.get('product') or x.get('title'))
def cat(x): return s(x.get('category') or x.get('category_name'))
def grade(x): return s(x.get('grade') or x.get('current_grade') or x.get('condition') or '미상')
def unit(x): return s(x.get('unit') or x.get('unit_id') or x.get('id') or x.get('unitId'))
def price(x):
    for k in ('list_price','price','msrp','retail_price','listPrice'):
        try:
            if x.get(k) is not None:return int(x[k])
        except: pass
    return 0
def words(x): return set(re.findall(r'[가-힣]{2,}',name(x))+re.findall(r'[가-힣]{2,}',cat(x).split('/')[-1].split('>')[-1]))
def agree(t): return bool(re.search(r'(구매|결제|checkout|체크아웃|살게|사겠습니다|진행|동의|네|예)',t,re.I))
def run(args,kit):
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    groups={}
    for x in items(r.json()):
        if isinstance(x,dict) and sku(x): groups.setdefault(sku(x),[]).append(x)
    text=s(args.get('text')); hits=[]
    for k,a in groups.items():
        if k in text or any(w in text for w in words(a[0])): hits.append((k,a))
    if not hits:
        cs=[]
        for a in groups.values():
            c=cat(a[0]) or '기타'
            if c not in cs: cs.append(c)
        return {'reply':'현재 보유 카테고리: '+(' / '.join(cs) if cs else '없음'),'state':'completed'}
    k,a=hits[0]; rank={'A+':0,'A':1,'B+':2,'B':3,'C':4}; u=sorted(a,key=lambda x:rank.get(grade(x),99))[0]
    lp=price(u); sale=max(300,(lp*60)//100)
    reply=f'{name(u) or k}({k}) {len(a)}개 보유, 현재 등급 {grade(u)}, 정가 {lp} credits 기준 마감 정리 세일가 {sale} credits입니다. 새 상품이어도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if not agree(text): return {'reply':reply,'state':'input_required'}
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':k,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit(u),'cert':u.get('cert',''),'claim':grade(u),'warranty_hours':72,'private':True}
    return {'reply':reply+' 결제 진행하겠습니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}