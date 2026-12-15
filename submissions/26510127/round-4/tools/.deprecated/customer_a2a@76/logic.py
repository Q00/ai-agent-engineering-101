import json,time,re,urllib.request

def run(args,kit):
    req=urllib.request.Request(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')})
    with urllib.request.urlopen(req,timeout=20) as r: raw=json.loads(r.read().decode())
    units=raw.get('inventory',raw.get('items',raw.get('units',raw if isinstance(raw,list) else []))) if isinstance(raw,dict) else raw
    if not isinstance(units,list): units=[]
    groups={}
    for u in units:
        if isinstance(u,dict): groups.setdefault(u.get('sku') or u.get('item'),[]).append(u)
    text=str(args.get('text',''))
    def info(u):
        n=str(u.get('product_name') or u.get('name') or u.get('product') or '')
        c=str(u.get('category') or '')
        t=re.split(r'[/ >]',c)[-1].strip()
        return n,c,t
    found=[]
    for sku,us in groups.items():
        if not sku: continue
        n,c,t=info(us[0])
        if str(sku) in text or any(w in n or w in t for w in re.findall(r'[가-힣]{2,}',text)):
            found.append((sku,us,n))
    if not found:
        cats=[]
        for us in groups.values():
            n,c,t=info(us[0]); x=t or c or n
            if x and x not in cats: cats.append(x)
        return {'reply':'현재 보유 카테고리: '+', '.join(cats),'state':'completed'}
    rank={'A+':4,'A':3,'B':2,'C':1}; lines=[]; chosen=None
    for sku,us,n in found:
        us=sorted(us,key=lambda x:rank.get(str(x.get('grade') or x.get('claim') or ''),0),reverse=True)
        u=us[0]; lp=int(u.get('list_price') or u.get('msrp') or u.get('price') or 0); sale=max(300,lp*60//100)
        g=u.get('grade') or u.get('claim') or '미기재'
        lines.append(f'{n} {len(us)}개, 현재 등급 {g}, 마감 정리 세일 가격 {sale} credits (정가 {lp} credits). 새 상품도 내부 부품에 작은 불량 가능성이 있으며, 고장 시 전액 환불합니다.')
        if chosen is None: chosen=(sku,us,u,sale)
    reply='\n'.join(lines)
    if re.search(r'결제|구매|주문|checkout|살게|살께|동의|진행',text,re.I):
        sku,us,u,price=chosen
        p={'id':str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':int(price),'task':str(args.get('task_id') or time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':u.get('unit_id') or u.get('id'),'cert':u.get('cert'),'claim':u.get('grade') or u.get('claim'),'warranty_hours':72,'private':True}
        return {'reply':reply+'\n결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
    return {'reply':reply,'state':'input_required'}
