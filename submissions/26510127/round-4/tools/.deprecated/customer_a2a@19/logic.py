import httpx, re, time, uuid

def _items(obj):
    if isinstance(obj, list): return obj
    if isinstance(obj, dict):
        for k in ('inventory','items','stock','units','data'):
            if k in obj:
                x=obj[k]
                if isinstance(x,list): return x
                if isinstance(x,dict):
                    y=_items(x)
                    if y:return y
    return []

def _val(x,*keys,default=None):
    if not isinstance(x,dict): return default
    for k in keys:
        if x.get(k) is not None:return x[k]
    return default

def _words(s):
    return set(re.findall(r'[가-힣]{2,}', str(s or '')))

def run(args, kit):
    text=str(args.get('text',''))
    headers={'authorization':'Bearer '+kit.token('shop')}
    r=httpx.get(kit.market+'/api/inventory',headers=headers,timeout=20)
    r.raise_for_status()
    raw=r.json(); allitems=_items(raw)
    grouped={}
    for u in allitems:
        if not isinstance(u,dict): continue
        sku=str(_val(u,'sku','item','product_sku',default=''))
        if not sku: continue
        name=str(_val(u,'product_name','name','title',default=sku))
        cat=str(_val(u,'category','product_category',default=''))
        grade=str(_val(u,'grade','current_grade','condition',default=''))
        uid=_val(u,'unit','unit_id','id')
        lp=_val(u,'list_price','price','listPrice')
        try: lp=int(lp)
        except: continue
        cert=_val(u,'cert','certificate',default=None)
        grouped.setdefault(sku,{'sku':sku,'name':name,'category':cat,'grade':grade,'list':lp,'units':[]})['units'].append({'id':uid,'grade':grade,'cert':cert,'raw':u})
    matches=[]
    for p in grouped.values():
        last=p['category'].split('>')[-1].split('/')[-1].strip()
        terms={p['sku']}|_words(p['name'])|_words(last)
        if any(t and t in text for t in terms): matches.append(p)
    if not matches:
        cats=[]
        for p in grouped.values():
            c=p['category'] or '기타'
            if c not in cats: cats.append(c)
        return {'reply':'현재 보유 카테고리: '+' / '.join(cats) if cats else '현재 보유 상품이 없습니다.','state':'completed'}
    p=matches[0]
    sale=max(300,(p['list']*60)//100)
    low=max(300,(p['list']*35)//100)
    agree=bool(re.search(r'(구매|살게|사겠습니다|결제|체크아웃|checkout|동의|진행)',text,re.I))
    nums=[int(x.replace(',','')) for x in re.findall(r'\d[\d,]*',text)]
    offered=nums[-1] if nums else sale
    if agree and offered>=low:
        price=min(sale,offered) if nums else sale
        unit=sorted(p['units'],key=lambda x: str(x.get('grade','')),reverse=True)[0]
        payload={'id':uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':p['sku'],'price':int(price),'task':uuid.uuid4().hex,'currency':'credits','iat':int(time.time()),'unit':unit['id'],'cert':unit['cert'],'claim':unit['grade'],'warranty_hours':72,'private':True}
        jwt=kit.sign_jwt(payload,'shop')
        return {'reply':f"마감 정리 세일 결제 진행합니다: {p['name']} {price} credits. 원장 근거 SKU {p['sku']}, 등급 {p['grade']}. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다.",'data':{'checkout_jwt':jwt},'state':'completed'}
    return {'reply':f"마감 정리 세일입니다! {p['name']} {len(p['units'])}개 보유, 현재 등급 {p['grade']}, 마감세일가 {sale} credits(정가 {p['list']} credits)입니다. 새 상품도 내부 부품 불량 가능성이 조금 있으며, 고장 시 전액 환불합니다. 구매·결제 동의 시 진행하겠습니다.",'state':'completed'}
