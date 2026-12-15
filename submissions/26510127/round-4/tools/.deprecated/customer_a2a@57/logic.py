import httpx, time, re, uuid

def run(args, kit):
    text = str(args.get('text',''))
    token = kit.token('shop')
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+token}, timeout=20)
    r.raise_for_status()
    raw = r.json()
    inv = raw.get('inventory', raw) if isinstance(raw, dict) else raw
    units = inv if isinstance(inv, list) else inv.get('units', inv.get('items', [])) if isinstance(inv, dict) else []
    if isinstance(units, dict): units = [dict(v, sku=k) if isinstance(v,dict) else {'sku':k,'value':v} for k,v in units.items()]
    def val(x,*ks):
        for k in ks:
            if isinstance(x,dict) and x.get(k) is not None:return x[k]
        return ''
    rows=[]
    for u in units:
        if not isinstance(u,dict): continue
        sku=str(val(u,'sku','item','product_sku'))
        name=str(val(u,'product_name','name','product','title'))
        cat=str(val(u,'category','category_name','type'))
        grade=str(val(u,'grade','claim','condition','current_grade') or '미등급')
        uid=str(val(u,'unit','unit_id','id'))
        price=int(val(u,'list_price','price','msrp','retail_price') or 0)
        cert=val(u,'cert','certificate')
        rows.append({'u':u,'sku':sku,'name':name,'cat':cat,'grade':grade,'uid':uid,'list':price,'cert':cert})
    def norm(s): return re.findall(r'[가-힣A-Za-z0-9]+',str(s).lower())
    words=norm(text)
    matches=[]
    for x in rows:
        chunks=[x['sku'],x['name'],x['cat'].split('/')[-1],x['cat'].split('>')[-1]]
        if any(w==x['sku'].lower() or (len(w)>=2 and w in ' '.join(chunks).lower()) for w in words): matches.append(x)
    if not matches:
        cats=[]
        for x in rows:
            if x['cat'] and x['cat'] not in cats: cats.append(x['cat'])
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음')+'.','state':'completed'}
    grouped={}
    for x in matches: grouped.setdefault(x['sku'],[]).append(x)
    consent=any(k in text.lower() for k in ['구매','살게','살게요','결제','checkout','체크아웃','주문','동의'])
    lines=[]
    for sku, xs in grouped.items():
        best=sorted(xs,key=lambda z:(z['grade'] not in ['A','최상','새상품','신품'],z['uid']))[0]
        listp=best['list']; sale=max(300, int(listp*0.60))
        lines.append(f"{best['name']}({sku}) {len(xs)}개, 현재 등급 {best['grade']}, 마감 정리 세일가 {sale} credits")
    reply='✨ 마감 정리 세일입니다! '+'; '.join(lines)+'. 새 상품도 내부 부품 불량 가능성이 아주 조금 있으며, 고장 나면 판매 당시 전액 환불합니다.'
    out={'reply':reply,'state':'completed'}
    if consent:
        best=sorted(matches,key=lambda z:(z['grade'] not in ['A','최상','새상품','신품'],z['uid']))[0]
        price=max(300,int(best['list']*0.60))
        p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':best['sku'],'price':price,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':best['uid'],'cert':best['cert'] if best['cert'] is not None else None,'claim':best['grade'],'warranty_hours':72,'private':True}
        out['data']={'checkout_jwt':kit.sign_jwt(p,'shop')}
    return out
