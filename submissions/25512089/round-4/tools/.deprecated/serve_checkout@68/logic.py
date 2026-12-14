import httpx, uuid, time, re

def _text(args):
    t = args.get('text') or ''
    d = args.get('data') or {}
    if isinstance(d, dict):
        t += ' ' + ' '.join(str(v) for v in d.values())
    return t, d

def _qty(t, d):
    for k in ('qty','quantity','수량'):
        if isinstance(d, dict) and d.get(k) is not None:
            try: return max(1, int(d[k]))
            except: pass
    m = re.search(r'(\d+)\s*(?:개|병|병입|단위|개입)?', t)
    return int(m.group(1)) if m else 1

def _expired(u):
    x = u.get('expires_at') or u.get('expiry') or u.get('expiration')
    if not x: return False
    try:
        if isinstance(x, (int,float)): return x < time.time()
        return str(x).replace('Z','+00:00') < time.strftime('%Y-%m-%dT%H:%M:%S')
    except: return False

def run(args, kit):
    if kit.testing:
        units = [{'sku':'water_500ml','unit':'병','grade':'C','cert':'cert-c-1','price':2850,'name':'생수','expires_at':'2099-12-31T00:00:00'}]
    else:
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=15)
        r.raise_for_status(); units = r.json()['units']
    t, d = _text(args); low=t.lower()
    sku = d.get('sku') if isinstance(d,dict) else None
    requested_grade = d.get('grade') if isinstance(d,dict) else None
    mg = re.search(r'([abc])\s*등급', low, re.I)
    if mg: requested_grade=mg.group(1).upper()
    q=_qty(t,d)
    candidates=[]
    for u in units:
        if _expired(u): continue
        us=str(u.get('sku','')).lower(); name=str(u.get('name',u.get('product_name',''))).lower()
        if sku and str(sku).lower()!=us: continue
        if not sku and not any(x in low for x in (us,name,'생수','물')): continue
        if requested_grade and str(u.get('grade','')).upper()!=str(requested_grade).upper(): continue
        avail=int(u.get('quantity',u.get('qty',1)) or 0)
        if avail>=q: candidates.append(u)
    if not candidates:
        return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효한 재고가 없습니다.'}
    u=candidates[0]; price=int(u.get('price',u.get('sale_price',0)) or 0)
    if price<=0: return {'state':'rejected','reply':'현재 판매 가격이 설정되지 않은 상품입니다.'}
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name','생수')} {u['grade']}등급 {q}개, 개당 {price}크레딧입니다. 결제 정보를 전달합니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
