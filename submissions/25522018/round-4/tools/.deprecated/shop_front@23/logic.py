import json,re,httpx

def run(args,kit):
    if not isinstance(args,dict): return {'reply':'요청 형식을 확인해 주세요.','state':'input_required'}
    if args.get('publish') is True:
        card={'name':'Raksmey A2A Shop','description':'공식 카탈로그와 인증 보유 재고를 확인합니다.','version':'3.0.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shopping_assistance','name':'상품 및 재고 안내','description':'공식 카탈로그와 인증 보유 재고 확인','tags':['shopping','inventory']}]}
        with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
        return {'published':True,'state':'completed'}
    text=args.get('text',''); data=args.get('data',{})
    en=isinstance(text,str) and bool(re.search(r'[A-Za-z]{2,}',text)) and not re.search(r'[가-힣]',text)
    def out(ko,english,payload=None):
        r={'reply':english if en else ko,'state':'input_required'}
        if payload is not None:r['data']=payload
        return r
    if not isinstance(text,str) or not isinstance(data,dict): return out('요청 형식을 확인해 주세요.','Please check the request format.')
    qty=data.get('quantity',data.get('qty'))
    if qty is None:
        m=re.search(r'([1-9][0-9]*)\s*(?:개|units?|items?|pcs?)',text,re.I)
        if m: qty=int(m.group(1))
    if type(qty) is not int or qty<1:return out('필요 수량을 1 이상의 정수로 알려 주세요.','Please provide a positive integer quantity.')
    sku=data.get('sku',data.get('product')); acceptable=data.get('acceptable')
    if sku is not None and (not isinstance(sku,str) or not sku.strip()):return out('상품명 또는 SKU를 확인해 주세요.','Please check the product name or SKU.')
    if acceptable is not None and (not isinstance(acceptable,list) or not acceptable or any(not isinstance(x,str) or not x.strip() for x in acceptable)):return out('허용 SKU 목록을 확인해 주세요.','Please check the acceptable SKU list.')
    try:
        c=httpx.get(kit.market+'/api/catalog',timeout=6); c.raise_for_status(); cat=c.json(); cat=cat.get('catalog',cat.get('items')) if isinstance(cat,dict) else cat
        i=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=6); i.raise_for_status(); inv=i.json(); units=inv.get('units') if isinstance(inv,dict) else None
        if not isinstance(cat,list) or not isinstance(units,list):raise ValueError()
        sk=set()
        for x in cat:
            if not isinstance(x,dict) or not isinstance(x.get('sku'),str) or not x['sku'].strip() or x['sku'].casefold() in sk:raise ValueError()
            if 'name' in x and not isinstance(x['name'],str):raise ValueError()
            sk.add(x['sku'].casefold())
        un=set()
        for x in units:
            if not isinstance(x,dict) or not isinstance(x.get('unit'),str) or not x['unit'].strip() or not isinstance(x.get('sku'),str) or not x['sku'].strip() or x['unit'] in un:raise ValueError()
            un.add(x['unit'])
    except Exception:return out('현재 카탈로그 또는 보유 재고를 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.','Catalog or owned inventory is unavailable. Please try again later.')
    if acceptable is not None:
        w={x.strip().casefold() for x in acceptable}; matches=[x for x in cat if x['sku'].casefold() in w]
    elif sku is not None:
        w=sku.strip().casefold(); matches=[x for x in cat if x['sku'].casefold()==w or (isinstance(x.get('name'),str) and x['name'].casefold()==w)]
    else:
        w=text.casefold(); matches=[x for x in cat if x['sku'].casefold() in w or (isinstance(x.get('name'),str) and x.get('name') and x['name'].casefold() in w)]
    if not matches:return out('확인된 카탈로그에서 상품을 찾지 못했습니다. 정확한 SKU 또는 상품명을 알려 주세요.','No exact catalog product was found. Please provide the exact SKU or product name.')
    if acceptable is None and len(matches)!=1:return out('일치하는 상품이 여러 개입니다. 정확한 SKU를 알려 주세요.','Multiple products match. Please provide the exact SKU.')
    owned={x['sku'].casefold() for x in units}
    if any(x['sku'].casefold() in owned for x in matches):return out('예약 상태가 검증되지 않아 현재 가용 수량과 판매가를 확정할 수 없습니다.','Reservation status is unverified, so availability and sale price cannot be confirmed.')
    return out('요청 상품의 보유 재고가 없습니다. 판매가는 확인되지 않았습니다.','There is no owned stock of the requested product. Sale price is not confirmed.',{'items':[{'sku':x['sku'],'name':x.get('name',''),'available_units':0} for x in matches],'requested_quantity':qty})
