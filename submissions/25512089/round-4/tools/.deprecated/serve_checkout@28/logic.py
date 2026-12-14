import httpx, uuid, time, re

def _norm(s):
    return str(s or '').strip().lower().replace(' ', '').replace('-', '')

def _units(kit):
    if kit.testing:
        return [{'sku':'water_c','name':'생수','unit':'water-c-001','grade':'C','cert':'cert-water-c-001','price':2850,'expires_at':'2099-12-31'},{'sku':'rice_b','name':'쌀','unit':'rice-b-001','grade':'B','cert':'cert-rice-b-001','price':3100,'expires_at':'2099-12-31'},{'sku':'water_expired','name':'생수','unit':'water-expired-001','grade':'C','cert':'cert-expired','price':2800,'expires_at':'2000-01-01'}]
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); return r.json()['units']

def run(args, kit):
    text=str(args.get('text') or ''); data=args.get('data') or {}; sku=data.get('sku') or args.get('sku'); grade=data.get('grade') or args.get('grade')
    try: qty=int(data.get('qty') or data.get('quantity') or args.get('qty') or 1)
    except: qty=0
    if not sku:
        m=re.search(r'(?i)([a-z][a-z0-9_-]+)',text)
        if m and any(x in m.group(1).lower() for x in ('water','rice','egg','kimchi','tea','tofu')): sku=m.group(1)
        elif '생수' in text or re.search(r'(?<!상)\b물\b',text): sku='water'
        elif '쌀' in text: sku='rice'
    if not grade:
        m=re.search(r'([ABC])\s*등급',text,re.I); grade=m.group(1).upper() if m else None
    if qty != 1: return {'state':'rejected','reply':'현재 주문은 한 번에 1개만 처리할 수 있습니다.'}
    today=time.strftime('%Y-%m-%d',time.gmtime()); chosen=None; key=_norm(sku)
    for u in _units(kit):
        if u.get('expires_at') and str(u['expires_at']) < today: continue
        names=[_norm(u.get(x)) for x in ('sku','name','product','item')]
        if not key or (key not in names and not any(key in n for n in names)): continue
        if grade and str(u.get('grade','')).upper()!=grade: continue
        chosen=u; break
    if not chosen: return {'state':'rejected','reply':'요청하신 상품이나 등급의 유효한 재고가 없습니다.'}
    price=int(chosen.get('price') or chosen.get('selling_price') or chosen.get('unit_price') or 0)
    if price<=0: return {'state':'rejected','reply':'상품 가격을 확인할 수 없습니다.'}
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':chosen['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':chosen['unit'],'claim':chosen['grade'],'cert':chosen['cert']}
    return {'state':'completed','reply':f"{chosen.get('name',chosen['sku'])} {chosen['grade']}등급 1개, {price}크레딧입니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop')}}

def _handle(args,kit): return run(args,kit)
