import httpx, time, re

def words(s): return set(re.findall(r'[가-힣]{2,}', s or ''))
def units(p):
    for k in ('units','stock','inventory'):
        if isinstance(p.get(k),list): return p[k]
    return []
def grade(u): return u.get('grade') or u.get('claim') or '미상'
def price(p): return int(p.get('list_price',p.get('price',p.get('listPrice',0))))
def run(args,kit):
    text=args.get('text','')
    r=httpx.get(kit.market+'/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')},timeout=20)
    r.raise_for_status(); data=r.json()
    ps=data if isinstance(data,list) else next((data.get(k) for k in ('items','inventory','products','stock') if isinstance(data.get(k),list)),[])
    q=words(text); found=[]
    for p in ps:
        sku=str(p.get('sku','')); name=str(p.get('name') or p.get('product_name') or p.get('productName') or '')
        cat=str(p.get('category') or '').replace('/','>').split('>')[-1]
        if units(p) and ((sku and sku in text) or q & (words(name)|words(cat))): found.append((p,units(p)))
    if not found:
        cats=[]
        for p in ps:
            c=str(p.get('category') or '').replace('/','>').split('>')[-1]
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    p,us=found[0]; sku=str(p.get('sku','')); name=str(p.get('name') or p.get('product_name') or p.get('productName') or sku); lp=price(p)
    sale=max(300,int(lp*.60)); rank={'S':0,'A':1,'B':2,'C':3,'D':4}; u=sorted(us,key=lambda x:rank.get(str(grade(x)).upper(),9))[0]; g=grade(u); uid=u.get('unit') or u.get('unit_id') or u.get('id')
    reply=f'{name} {len(us)}개, 현재 등급 {g}, 마감 정리 세일 가격 {sale}크레딧입니다. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 시 전액 환불합니다. 정가 {lp}크레딧 근거입니다.'
    if not re.search(r'구매|살게|결제|checkout|체크아웃|동의|주문',text,re.I): return {'reply':reply,'state':'input_required'}
    now=int(time.time()); payload={'id':f'{kit.name}-{now}-{uid}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':f'sale-{kit.name}-{now}-{uid}','currency':'credits','iat':now,'unit':uid,'cert':u.get('cert',''),'claim':g,'warranty_hours':72,'private':True}
    return {'reply':reply,'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
