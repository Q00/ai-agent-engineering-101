import time, re, uuid
import httpx

def _items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units','data'):
            if isinstance(obj.get(k), (list,dict)): return _items(obj[k])
    return []

def _get(x,*ks,default=None):
    if not isinstance(x,dict): return default
    for k in ks:
        if k in x and x[k] is not None: return x[k]
    return default

def _words(s):
    return set(re.findall(r'[가-힣]{2,}', str(s or '')))

def run(args, kit):
    text=str(args.get('text',''))
    headers={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=20)
    inv=r.json()
    raw=_items(inv)
    units=[]
    for x in raw:
        if not isinstance(x,dict): continue
        sku=_get(x,'sku','item','product_sku')
        if not sku: continue
        qty=_get(x,'qty','quantity','count',default=1)
        try: qty=int(qty)
        except: qty=1
        if qty<=0: continue
        name=str(_get(x,'name','product_name','title',default=sku))
        cat=str(_get(x,'category','category_name','type',default=''))
        grade=str(_get(x,'grade','current_grade','condition',default=''))
        price=_get(x,'list_price','price','msrp','retail_price')
        try: price=int(price)
        except: continue
        unitid=_get(x,'unit','unit_id','id')
        cert=_get(x,'cert',default=None)
        for i in range(qty):
            units.append({'sku':str(sku),'name':name,'cat':cat,'grade':grade,'list':price,'unit':unitid,'cert':cert})
    matches=[]
    for u in units:
        hay=_words(u['name']) | _words(u['cat'].split('/')[-1])
        if str(u['sku']) in text or hay.intersection(_words(text)):
            matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            c=u['cat'] or u['name']
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+(' · '.join(cats) if cats else '없음'),'state':'completed'}
    u=sorted(matches,key=lambda z: ({'A':0,'상':0,'B':1,'중':1,'C':2,'하':2}.get(z['grade'],9),z['list']))[0]
    sale=max(300,(u['list']*60)//100)
    floor=max(300,(u['list']*35)//100)
    agree=bool(re.search(r'(구매|살게|사고|결제|checkout|체크아웃|동의|진행)',text,re.I))
    if agree:
        now=int(time.time())
        payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':now,'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':72,'private':True}
        return {'reply':f"{u['name']} {u['grade']} 등급 1개, 마감 정리 세일 {sale} credits입니다. 결제를 진행합니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')},'state':'completed'}
    return {'reply':f"{u['name']} {u['grade']} 등급, 현재 {sum(1 for z in units if z['sku']==u['sku'])}개 보유, 마감 정리 세일 {sale} credits입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 구매 동의 또는 결제를 말씀해 주세요.",'state':'input_required'}