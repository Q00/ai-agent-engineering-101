import json,time,re,datetime,math,sys
import httpx

def run(args,kit):
    try: sys.__stdout__.reconfigure(encoding='utf-8')
    except Exception: pass
    def ask(s): return {'reply':s,'state':'input_required'}
    if not isinstance(args,dict): return ask('요청 형식을 확인해 주세요.')
    if args.get('publish') is True:
        card={'name':'Raksmey A2A Shop','description':'Shopping assistance; availability and prices require confirmation.','version':'5.0.0','capabilities':{'streaming':False,'pushNotifications':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shopping_assistance','name':'Shopping assistance','description':'Product enquiries and availability checks','tags':['shopping']}]}
        with open('card.json','w',encoding='utf-8') as f: json.dump(card,f,ensure_ascii=False)
        return {'published':True}
    d=args.get('data')
    if d is None: d={}
    if not isinstance(d,dict): return ask('상품 데이터 형식이 올바르지 않습니다.')
    text=args.get('text') or ''
    if not isinstance(text,str): return ask('요청 형식을 확인해 주세요.')
    qty=d.get('quantity',d.get('qty'))
    if qty is None:
        matches=re.findall(r'(?<![\w])([1-9][0-9]*)\s*(?:개|개입|units?\b|items?\b|pcs?\b)',text,re.I)
        if len(matches)==1: qty=int(matches[0])
    if isinstance(qty,bool) or not isinstance(qty,int) or qty<1: return ask('필요 수량을 1 이상의 정수로 알려 주세요.')
    product=d.get('sku',d.get('product')); acceptable=d.get('acceptable')
    if product is not None and (not isinstance(product,str) or not product.strip()): return ask('상품명 또는 SKU를 확인해 주세요.')
    if acceptable is not None and (not isinstance(acceptable,list) or not acceptable or any(not isinstance(x,str) or not x.strip() for x in acceptable)): return ask('허용 SKU 목록을 확인해 주세요.')
    try:
        r=httpx.get(kit.market+'/api/catalog',timeout=15); r.raise_for_status(); catalog=r.json()
        if isinstance(catalog,dict): catalog=catalog.get('catalog',catalog.get('items'))
        if not isinstance(catalog,list) or any(not isinstance(x,dict) or not isinstance(x.get('sku'),str) or not x['sku'].strip() or not isinstance(x.get('name'),str) or not x['name'].strip() for x in catalog): raise ValueError('catalog')
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); inv=r.json()
        units=inv.get('units') if isinstance(inv,dict) else None
        if not isinstance(units,list): raise ValueError('inventory')
        counts={}; seen=set()
        for u in units:
            if not isinstance(u,dict) or not isinstance(u.get('sku'),str) or not u['sku'].strip() or not isinstance(u.get('unit'),str) or not u['unit'] or u['unit'] in seen or 'expires_at' not in u: raise ValueError('unit')
            seen.add(u['unit']); exp=u['expires_at']
            if exp is None:
                if u.get('kind')!='goods': raise ValueError('expiry')
            else:
                if isinstance(exp,bool): raise ValueError('expiry')
                if isinstance(exp,(int,float)): t=float(exp)
                elif isinstance(exp,str):
                    try: t=float(exp)
                    except ValueError:
                        dt=datetime.datetime.fromisoformat(exp.replace('Z','+00:00'))
                        if dt.tzinfo is None: raise ValueError('timezone')
                        t=dt.timestamp()
                else: raise ValueError('expiry')
                if not math.isfinite(t): raise ValueError('expiry')
                if t<=time.time(): continue
            k=u['sku'].casefold(); counts[k]=counts.get(k,0)+1
    except Exception: return ask('현재 카탈로그 또는 보유 재고를 확인할 수 없습니다. 잠시 후 다시 문의해 주세요.')
    def match_text(s):
        s=s.casefold(); return [x for x in catalog if x['name'].casefold() in s or re.search(r'(?<![\w])'+re.escape(x['sku'].casefold())+r'(?![\w])',s)]
    if acceptable is not None:
        wanted={s.strip().casefold() for s in acceptable}; candidates=[x for x in catalog if x['sku'].casefold() in wanted]
        if product:
            p=product.strip().casefold(); candidates=[x for x in candidates if p in (x['sku'].casefold(),x['name'].casefold())]
    elif product:
        p=product.strip().casefold(); candidates=[x for x in catalog if p in (x['sku'].casefold(),x['name'].casefold())]
    else: candidates=match_text(text)
    if not candidates: return ask('확인된 카탈로그에서 상품을 찾지 못했습니다. SKU 또는 상품명을 알려 주세요.')
    if acceptable is None and len(candidates)!=1: return ask('일치하는 상품이 여러 개입니다. 정확한 SKU를 알려 주세요.')
    available=[{'sku':x['sku'],'name':x['name'],'available_units':counts.get(x['sku'].casefold(),0)} for x in candidates]
    sufficient=[x for x in available if x['available_units']>=qty]
    if not sufficient: return {'reply':'요청 수량을 충족하는 미만료 보유 재고가 없습니다. 판매가는 확인되지 않았습니다.','data':{'items':available,'requested_quantity':qty},'state':'input_required'}
    return {'reply':'요청 수량을 충족하는 미만료 보유 재고가 확인되었습니다. 재고는 변동될 수 있으며 판매가와 거래 조건은 아직 확정되지 않았습니다.','data':{'items':sufficient,'requested_quantity':qty},'state':'input_required'}
