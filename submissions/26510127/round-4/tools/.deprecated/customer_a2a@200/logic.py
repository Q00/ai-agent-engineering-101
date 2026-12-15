import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text', ''))
    if getattr(kit, 'testing', False):
        units = [{'sku':'TESTSOFA','product_name':'테스트 소파','category':'가구>소파','grade':'A','list_price':1000,'unit':'u1','cert':'c1'}]
    else:
        token = kit.token('shop')
        r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer ' + token}, timeout=20)
        r.raise_for_status()
        raw = r.json()
        units = raw.get('inventory', raw.get('items', raw if isinstance(raw, list) else [])) if isinstance(raw, dict) else raw
        if isinstance(units, dict): units = units.get('items', units.get('units', []))
    def val(x, *keys):
        for k in keys:
            if isinstance(x, dict) and x.get(k) is not None: return x[k]
        return ''
    def words(s): return set(re.findall(r'[가-힣]{2,}', str(s)))
    groups = {}
    for u in units:
        groups.setdefault(str(val(u,'sku','item','product_sku')), []).append(u)
    matches = []
    for sku, arr in groups.items():
        u = arr[0]
        name = str(val(u,'product_name','name','product'))
        cat = str(val(u,'category'))
        tail = re.split(r'[>/]', cat)[-1]
        if sku.lower() in text.lower() or (words(name) | words(tail)) & words(text): matches.append((sku, arr, name))
    if not matches:
        cats = []
        for arr in groups.values():
            c = str(val(arr[0], 'category'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + ' / '.join(cats), 'state':'completed'}
    sku, arr, name = matches[0]
    def grade(u): return str(val(u,'grade','claim','condition') or '미기재')
    rank = {'A+':0,'A':1,'B':2,'C':3}
    arr = sorted(arr, key=lambda u: rank.get(grade(u), 9))
    u = arr[0]
    list_price = int(val(u,'list_price','price','listPrice') or 0)
    price = max(300, (list_price * 60) // 100)
    reply = f'마감 정리 세일입니다. {name} {len(arr)}개 보유, 현재 등급 {grade(u)}, 마감 세일가 {price} credits입니다(정가 {list_price} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매가 전액 환불합니다.'
    agree = any(x in text.lower() for x in ['동의','구매','결제','체크아웃','checkout','살게','사겠습니다'])
    if not agree: return {'reply':reply, 'state':'completed'}
    payload = {'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':val(u,'unit','unit_id','id'),'claim':grade(u),'warranty_hours':72,'private':True}
    cert = val(u,'cert','certificate')
    if cert: payload['cert'] = cert
    return {'reply':reply+' 체크아웃 정보를 발급했습니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
