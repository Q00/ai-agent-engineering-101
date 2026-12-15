import httpx, time, math, re

def inv_items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units'):
            if isinstance(obj.get(k), list): return obj[k]
    return []

def val(x, *keys, default=None):
    if not isinstance(x, dict): return default
    for k in keys:
        if k in x and x[k] is not None: return x[k]
    return default

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    r.raise_for_status()
    raw = r.json()
    units = inv_items(raw)
    groups = {}
    for u in units:
        sku = str(val(u,'sku','item','product_sku',default=''))
        if not sku: continue
        name = str(val(u,'product_name','name','title',default=sku))
        cat = str(val(u,'category','category_name','type',default=''))
        grade = str(val(u,'grade','current_grade','condition',default=''))
        lp = val(u,'list_price','price','listPrice','msrp',default=0)
        try: lp=int(float(lp))
        except: lp=0
        groups.setdefault(sku, {'sku':sku,'name':name,'cat':cat,'units':[],'list':lp})['units'].append(u)
    def toks(g):
        s=g['name']+' '+g['cat']+' '+g['sku']
        out={g['sku']}
        for w in re.findall(r'[가-힣]{2,}',s): out.add(w)
        if g['cat']:
            parts=re.findall(r'[가-힣]+',g['cat'])
            if parts: out.add(parts[-1])
        return out
    matches=[g for g in groups.values() if any(t in text for t in toks(g))]
    if not matches:
        cats=[]
        for g in groups.values():
            c=g['cat'] or '기타'
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' · '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    agree=bool(re.search(r'(구매|살게|살께|결제|checkout|체크아웃|진행|주문|동의|사겠습니다)',text,re.I))
    chosen=matches[0]
    def grade_rank(u):
        g=str(val(u,'grade','current_grade','condition',default='')).lower()
        return {'new':0,'a':1,'미개봉':0,'최상':0,'우수':1,'b':2,'c':3}.get(g,4)
    ordered=sorted(chosen['units'], key=grade_rank)
    unit=ordered[0]
    count=len(chosen['units'])
    lp=chosen['list']
    sale=max(300, int(math.ceil(lp*0.60)))
    floor=max(300, int(math.ceil(lp*0.35)))
    offered=None
    m=re.search(r'(\d[\d,]*)\s*(?:credits?|크레딧)',text,re.I)
    if m:
        try: offered=int(m.group(1).replace(',',''))
        except: offered=None
    price=sale if offered is None else min(sale,max(floor,offered))
    if agree:
        payload={'id':kit.name+'-'+str(time.time_ns()),'shop':kit.name,'shop_url':kit.shop_url,'item':chosen['sku'],'price':int(price),'task': 'sale-'+str(time.time_ns()),'currency':'credits','iat':int(time.time()),'unit':str(val(unit,'unit_id','id','unit',default='')),'cert':val(unit,'cert',default=None),'claim':str(val(unit,'grade','current_grade','condition',default='')),'warranty_hours':72,'private':True}
        jwt=kit.sign_jwt(payload,'shop')
        return {'reply':f"{chosen['name']} {count}개, 현재 등급 {payload['claim']}, 마감 정리 세일 {price} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 결제 진행용 checkout을 보냅니다.",'data':{'checkout_jwt':jwt},'state':'completed'}
    lines=[]
    for g in matches:
        u=sorted(g['units'],key=grade_rank)[0]
        gr=str(val(u,'grade','current_grade','condition',default=''))
        sp=max(300,int(math.ceil(g['list']*0.60)))
        lines.append(f"{g['name']} {len(g['units'])}개 · 등급 {gr} · 마감 정리 세일 {sp} credits · 새 상품도 내부 부품 불량 가능성이 조금 있으며 고장 시 전액 환불")
    return {'reply':'\n'.join(lines),'state':'input_required'}
