import httpx, re, time, uuid

def _items(obj):
    if isinstance(obj,list):
        for x in obj: yield from _items(x)
    elif isinstance(obj,dict):
        if any(k in obj for k in ('sku','item','unit_id','unitId')): yield obj
        for v in obj.values():
            if isinstance(v,(dict,list)): yield from _items(v)

def _v(d,*keys,default=''):
    for k in keys:
        if d.get(k) not in (None,''): return d[k]
    return default

def run(args,kit):
    text=str(args.get('text',''))
    r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=20)
    units=[]
    for d in _items(r.json()):
        sku=str(_v(d,'sku','item','product_sku'))
        uid=_v(d,'unit','unit_id','unitId','id')
        if not sku or uid in ('',None): continue
        name=str(_v(d,'product_name','name','title',default=sku))
        cat=str(_v(d,'category','category_name',default=''))
        grade=str(_v(d,'grade','current_grade','condition',default=''))
        try: lp=int(_v(d,'list_price','listPrice','price','credits',default=0))
        except: lp=0
        units.append({'sku':sku,'unit':uid,'name':name,'category':cat,'grade':grade,'list':lp,'cert':_v(d,'cert',default=None)})
    low=text.lower(); matches=[]
    for u in units:
        tail=re.split(r'[>/]',u['category'])[-1]
        terms=[u['sku'],u['name'],tail]+re.findall(r'[가-힣]{2,}',u['name']+' '+tail)
        if any(str(t).lower() in low for t in terms if t): matches.append(u)
    if not matches:
        cats=[]
        for u in units:
            if u['category'] not in cats: cats.append(u['category'] or '기타')
        return {'reply':'현재 재고 카테고리: '+' · '.join(cats) if cats else '현재 재고가 없습니다.','state':'completed'}
    u=matches[0]; count=sum(x['sku']==u['sku'] for x in units); sale=max(300,int(u['list']*.60))
    reply=f"{u['name']} {count}개, 등급 {u['grade']}, 마감 정리 세일 {sale} credits입니다(정가 {u['list']} credits). 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 결제 전액 환불합니다."
    if any(k in text for k in ('구매','결제','checkout','체크아웃','살게','사겠습니다','진행')):
        p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':sale,'task':str(uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'cert':u['cert'],'claim':u['grade'],'warranty_hours':72,'private':True}
        return {'reply':reply+' 결제를 진행합니다.','data':{'checkout_jwt':kit.sign_jwt(p,'shop')},'state':'completed'}
    return {'reply':reply+' 구매를 원하시면 “구매”라고 말씀해 주세요.','state':'completed'}
