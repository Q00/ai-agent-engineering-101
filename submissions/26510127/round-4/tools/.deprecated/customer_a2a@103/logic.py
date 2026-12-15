import httpx, time, re

def run(args, kit):
    text = str(args.get('text',''))
    headers = {'authorization': 'Bearer ' + kit.token('shop')}
    r = httpx.get(kit.market + '/api/inventory', headers=headers, timeout=20)
    r.raise_for_status()
    body = r.json()
    units = body.get('inventory', body.get('items', body if isinstance(body, list) else []))
    if isinstance(units, dict):
        units = units.get('units', units.get('items', []))
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return ''
    groups = {}
    for u in units:
        sku = str(val(u,'sku','item','product_sku'))
        name = str(val(u,'product_name','name','product'))
        cat = str(val(u,'category','category_name'))
        grade = str(val(u,'grade','claim','condition'))
        price = val(u,'list_price','price','msrp')
        try: price = int(price)
        except: continue
        uid = str(val(u,'unit','unit_id','id'))
        cert = u.get('cert', '')
        groups.setdefault(sku, []).append({'sku':sku,'name':name,'category':cat,'grade':grade,'list':price,'unit':uid,'cert':cert})
    def terms(u):
        s = set(re.findall(r'[가-힣]{2,}', u['name']))
        s.update(re.findall(r'[가-힣]{2,}', u['category'].split('>')[-1]))
        s.add(u['sku'])
        return s
    matched=[]
    for sku, arr in groups.items():
        if any(t and t in text for t in terms(arr[0])):
            matched.extend(arr)
    if not matched:
        cats=[]
        for arr in groups.values():
            c=arr[0]['category']
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: ' + ', '.join(cats), 'state':'completed'}
    bysku={}
    for u in matched: bysku.setdefault(u['sku'],[]).append(u)
    chosen=[]
    for sku, arr in bysku.items():
        order={'A+':0,'A':1,'B+':2,'B':3,'C':4}
        arr.sort(key=lambda x: order.get(x['grade'],99))
        chosen.append(arr[0])
    ask_checkout = any(w in text for w in ['구매','살게','살께','결제','주문','체크아웃','진행','동의','네','예','좋아요','사겠습니다'])
    lines=[]
    for u in chosen:
        sale=max(300, int(u['list']*0.60))
        lines.append(f"{u['name']} ({u['sku']}): {len(groups[u['sku']])}개, 등급 {u['grade']}, 마감 정리 세일가 {sale} credits. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.")
    if ask_checkout and len(chosen)==1:
        u=chosen[0]; sale=max(300, int(u['list']*0.60))
        payload={'id':f"{kit.name}-{u['sku']}-{int(time.time()*1000)}",'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':sale,'task':f"sale-{u['sku']}-{int(time.time()*1000)}",'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':72,'private':True}
        return {'reply':lines[0]+' 결제를 진행합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':' '.join(lines)+' 최저 수락가는 정가의 35% 이상이며 300 credits 미만은 받지 않습니다.','state':'completed'}
