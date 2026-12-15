import time, uuid, re
import httpx

def run(args, kit):
    text = str(args.get('text',''))
    inv = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20).json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('units', [])
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return None
    groups = {}
    for u in units:
        sku = val(u,'sku','item','product_sku')
        if not sku: continue
        groups.setdefault(sku, []).append(u)
    matches=[]
    for sku, us in groups.items():
        u=us[0]
        name=str(val(u,'product_name','name','title') or '')
        cat=str(val(u,'category','category_name') or '')
        words=set(re.findall(r'[가-힣]{2,}',name+' '+cat.split('/')[-1]))
        if sku in text or any(w in text for w in words):
            matches.append((sku,us,name,cat))
    checkout = bool(re.search(r'결제|구매|살게|사겠습니다|checkout|주문|동의|네', text, re.I))
    if not matches:
        cats=sorted(set(str(val(u,'category','category_name') or '기타') for u in units))
        return {'reply':'현재 보유 카테고리: '+', '.join(cats), 'state':'completed'}
    lines=[]
    chosen=None
    for sku,us,name,cat in matches:
        us=sorted(us,key=lambda x:{'A':0,'B':1,'C':2}.get(str(val(x,'grade','claim') or 'C'),9))
        u=us[0]; grade=str(val(u,'grade','claim') or '미상'); list_price=int(val(u,'list_price','price','msrp') or 0)
        sale=max(300, int(list_price*0.60))
        lines.append(f'{name} | {len(us)}개 | 등급 {grade} | 마감 정리 세일 {sale} credits')
        if chosen is None: chosen=(sku,us,name,grade,list_price,sale,u)
    reply='\n'.join(lines)+'\n새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.'
    if checkout:
        sku,us,name,grade,list_price,sale,u=chosen
        unit=str(val(u,'unit','unit_id','id'))
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':unit,'cert':val(u,'cert') if val(u,'cert') is not None else None,'claim':grade,'warranty_hours':72,'private':True}
        return {'reply':reply+'\n체크아웃 정보를 발급합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':reply+'\n원하시면 결제 진행하겠습니다.','state':'input_required'}
