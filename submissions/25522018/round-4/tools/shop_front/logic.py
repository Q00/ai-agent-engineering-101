import json,re,httpx

def esc(x):
    if isinstance(x,str): return x.encode('unicode_escape').decode('ascii')
    if isinstance(x,list): return [esc(v) for v in x]
    if isinstance(x,dict): return {k:esc(v) for k,v in x.items()}
    return x

def run(args,kit):
    if not isinstance(args,dict): return {'reply':'요청 형식을 확인해 주세요.','state':'input_required'}
    text=args.get('text','')
    en=isinstance(text,str) and bool(re.search(r'[A-Za-z]{2,}',text)) and not bool(re.search(r'[가-힣]',text))
    def ans(ko,eng,data=None):
        out={'reply':eng if en else ko,'state':'input_required'}
        if data is not None: out['data']=data
        return esc(out)
    if args.get('publish') is True:
        card={'name':'Raksmey A2A Shop','description':'공식 카탈로그와 인증 보유 재고를 확인합니다.','version':'3.0.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shopping_assistance','name':'상품 및 재고 안내','description':'공식 카탈로그와 인증 보유 재고 확인','tags':['shopping','inventory']}]}
        with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=True)
        return {'published':True,'state':'completed'}
    if not isinstance(text,str) or not isinstance(args.get('data'),dict): return ans('요청 형식을 확인해 주세요.','Please check the request format.')
    d=args['data']; q=d.get('quantity',d.get('qty'))
    if q is None:
        m=re.search(r'([1-9][0-9]*)\s*(?:개|units?|items?|pcs?)',text,re.I); q=int(m.group(1)) if m else None
    if type(q) is not int or q<1: return ans('필요 수량을 1 이상의 정수로 알려 주세요.','Please provide a positive integer quantity.')
    sku=d.get('sku',d.get('product'))
    if sku is not None and (not isinstance(sku,str) or not sku.strip()): return ans('상품명 또는 SKU를 확인해 주세요.','Please check the product name or SKU.')
    try:
        a=httpx.get(kit.market+'/api/catalog',timeout=6); a.raise_for_status(); c=a.json()
        c=c.get('catalog',c.get('items')) if isinstance(c,dict) else c
        b=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=6); b.raise_for_status(); inv=b.json()
        units=inv.get('units') if isinstance(inv,dict) else None
        if not isinstance(c,list) or not isinstance(units,list): raise ValueError()
        seen=set()
        for x in c:
            if not isinstance(x,dict) or not isinstance(x.get('sku'),str) or not x['sku'].strip() or not isinstance(x.get('name'),str) or not x['name'].strip() or x['sku'].casefold() in seen: raise ValueError()
            seen.add(x['sku'].casefold())
        for u in units:
            if not isinstance(u,dict) or not isinstance(u.get('unit'),str) or not u['unit'].strip() or not isinstance(u.get('sku'),str) or not u['sku'].strip(): raise ValueError()
        wanted=sku.strip().casefold() if sku is not None else text.casefold()
        matches=[x for x in c if (x['sku'].casefold()==wanted or x['name'].casefold()==wanted)] if sku is not None else [x for x in c if x['sku'].casefold() in wanted or x['name'].casefold() in wanted]
    except Exception: return ans('현재 카탈로그 또는 보유 재고를 확인할 수 없습니다.','Catalog or owned inventory is unavailable. Please try again later.')
    if not matches: return ans('확인된 카탈로그에서 상품을 찾지 못했습니다.','No exact catalog product was found. Please provide the exact SKU.')
    if len(matches)!=1: return ans('일치하는 상품이 여러 개입니다.','Multiple products match. Please provide the exact SKU.')
    x=matches[0]; owned=sum(1 for u in units if u['sku'].casefold()==x['sku'].casefold())
    ko='확인된 보유 재고입니다.' if owned>=q else '요청 수량의 보유 재고가 없습니다. 판매가는 확인되지 않았습니다.'
    enm='Verified owned inventory is available.' if owned>=q else 'There is not enough owned stock. Sale price is not confirmed.'
    return ans(ko,enm,{'items':[{'sku':x['sku'],'name':x['name'],'available_units':owned}],'requested_quantity':q})