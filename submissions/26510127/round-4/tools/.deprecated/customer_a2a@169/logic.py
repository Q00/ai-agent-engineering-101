import time, re, httpx

def run(args, kit):
    text = str(args.get('text',''))
    r = httpx.get(kit.market + '/api/inventory', headers={'authorization':'Bearer '+kit.token('shop')}, timeout=20)
    inv = r.json()
    units = inv.get('inventory', inv.get('items', inv if isinstance(inv,list) else []))
    if isinstance(units, dict):
        units = units.get('units', [])
    def val(x,*ks):
        for k in ks:
            if k in x and x[k] is not None: return x[k]
        return ''
    groups = {}
    for u in units:
        if not isinstance(u,dict): continue
        sku=str(val(u,'sku','item','product_sku'))
        if not sku: continue
        groups.setdefault(sku,[]).append(u)
    def words(u):
        name=str(val(u,'product_name','name','title'))
        cat=str(val(u,'category','category_name'))
        tail=cat.split('>')[-1].split('/')[-1].strip()
        return [sku for sku in [str(val(u,'sku','item','product_sku'))] if sku] + re.findall(r'[가-힣]{2,}',name+' '+tail)
    matches=[]
    for sku, us in groups.items():
        if any(w and w in text for w in words(us[0])): matches.append((sku,us))
    agree=any(x in text.lower() for x in ['구매','결제','checkout','체크아웃','살게요','사겠습니다','동의','주문'])
    if not matches:
        cats=[]
        for us in groups.values():
            c=str(val(us[0],'category','category_name'))
            if c and c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(', '.join(cats) if cats else '없음'),'state':'completed'}
    sku, us=matches[0]
    def grade(u): return str(val(u,'grade','current_grade','condition') or '미표기')
    def rank(u): return {'A':0,'A+':0,'B':1,'C':2}.get(grade(u),3)
    unit=sorted(us,key=rank)[0]
    name=str(val(unit,'product_name','name','title') or sku)
    lp=int(val(unit,'list_price','price','original_price') or 0)
    sale=max(300,int(lp*0.60))
    reply=f'{name} {len(us)}개 보유, 현재 등급 {grade(unit)}, 마감 정리 세일 가격 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 판매 당시 전액 환불합니다(정가 {lp} credits).'
    if not agree: return {'reply':reply,'state':'input_required'}
    payload={'id':f'{kit.name}-{int(time.time()*1000)}','shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':sale,'task':str(args.get('task_id') or f'task-{time.time_ns()}'),'currency':'credits','iat':int(time.time()),'unit':str(val(unit,'unit','unit_id','id')),'claim':grade(unit),'warranty_hours':72,'private':True}
    cert=val(unit,'cert','certificate')
    if cert: payload['cert']=cert
    return {'reply':reply+' 결제 진행 가능합니다.','data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}