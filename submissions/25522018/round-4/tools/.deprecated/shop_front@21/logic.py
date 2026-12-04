import json,re,httpx

def run(args,kit):
    if not isinstance(args,dict): return {'reply':'요청 형식을 확인해 주세요.','state':'input_required'}
    if args.get('publish') is True:
        card={'name':'Raksmey A2A Shop','description':'인증 재고를 확인하며 예약 상태가 검증되지 않으면 가용성을 확약하지 않습니다.','version':'3.0.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shopping_assistance','name':'상품 및 재고 안내','description':'공식 카탈로그와 보유 재고 확인','tags':['쇼핑','재고','shopping']}]}
        with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
        return {'published':True}
    text=args.get('text',''); d=args.get('data',{})
    en=isinstance(text,str) and not re.search('[가-힣]',text) and bool(re.search('[A-Za-z]{2,}',text))
    def answer(ko,eng,data=None):
        r={'reply':eng if en else ko,'state':'input_required'}
        if data is not None:r['data']=data
        return r
    if not isinstance(text,str) or not isinstance(d,dict): return answer('요청 형식을 확인해 주세요.','Please check the request format.')
    q=d.get('quantity',d.get('qty'))
    if q is None:
        m=re.search(r'([1-9][0-9]*)\s*(개|units?|items?|pcs?)',text,re.I)
        if m:q=int(m.group(1))
    if type(q) is not int or q<1:return answer('필요 수량을 1 이상의 정수로 알려 주세요.','Please provide a positive integer quantity.')
    sku=d.get('sku',d.get('product')); allowed=d.get('acceptable')
    if sku is not None and (not isinstance(sku,str) or not sku.strip()):return answer('상품명 또는 SKU를 확인해 주세요.','Please check the product name or SKU.')
    if allowed is not None and (not isinstance(allowed,list) or not allowed or any(not isinstance(x,str) or not x.strip() for x in allowed)):return answer('허용 SKU 목록을 확인해 주세요.','Please check the acceptable SKU list.')
    try:
        a=httpx.get(kit.market+'/api/catalog',timeout=6); a.raise_for_status(); cat=a.json(); cat=cat.get('catalog',cat.get('items')) if isinstance(cat,dict) else cat
        b=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=6); b.raise_for_status(); v=b.json(); units=v.get('units') if isinstance(v,dict) else None
        if not isinstance(cat,list) or not isinstance(units,list): raise ValueError()
        sk=set(); un=set()
        for x in cat:
            if not isinstance(x,dict) or not isinstance(x.get('sku'),str) or not x['sku'].strip() or x['sku'].casefold() in sk: raise ValueError()
            if 'name' in x and not isinstance(x['name'],str): raise ValueError()
            sk.add(x['sku'].casefold())
        for u in units:
            if not isinstance(u,dict) or not isinstance(u.get('unit'),str) or not u['unit'].strip() or not isinstance(u.get('sku'),str) or not u['sku'].strip() or u['unit'] in un: raise ValueError()
            un.add(u['unit'])
    except Exception:return answer('현재 카탈로그 또는 보유 재고를 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.','Catalog or owned inventory is unavailable. Please try again later.')
    if allowed is not None: items=[x for x in cat if x['sku'].casefold() in {z.strip().casefold() for z in allowed}]
    elif sku is not None:
        p=sku.strip().casefold(); items=[x for x in cat if x['sku'].casefold()==p or (isinstance(x.get('name'),str) and x['name'].casefold()==p)]
    else:
        p=text.casefold(); items=[x for x in cat if x['sku'].casefold() in p or (isinstance(x.get('name'),str) and x.get('name') and x['name'].casefold() in p)]
    if not items:return answer('확인된 카탈로그에서 상품을 찾지 못했습니다. 정확한 SKU 또는 상품명을 알려 주세요.','No exact catalog product was found. Please provide the exact SKU or product name.')
    if allowed is None and len(items)!=1:return answer('일치하는 상품이 여러 개입니다. 정확한 SKU를 알려 주세요.','Multiple products match. Please provide the exact SKU.')
    owned={u['sku'].casefold() for u in units}
    if any(x['sku'].casefold() in owned for x in items):return answer('예약 상태가 검증되지 않아 현재 가용 수량과 판매가를 확정할 수 없습니다.','Reservation status is unverified, so availability and sale price cannot be confirmed.')
    return answer('요청 상품의 보유 재고가 없습니다. 판매가는 확인되지 않았습니다.','There is no owned stock of the requested product. Sale price is not confirmed.',{'items':[{'sku':x['sku'],'name':x.get('name',''),'available_units':0} for x in items],'requested_quantity':q})
