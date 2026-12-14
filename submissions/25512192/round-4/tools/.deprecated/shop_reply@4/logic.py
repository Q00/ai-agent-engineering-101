import httpx, re

def run(args, kit):
    text = str(args.get('text',''))
    token = kit.token('shop')
    headers = {'authorization':'Bearer '+token}
    inv = None
    for path in ['/api/inventory','/api/stock','/api/shop/inventory']:
        try:
            r=httpx.get(kit.market+path,headers=headers,timeout=8)
            if r.status_code < 300:
                inv=r.json(); break
        except Exception:
            pass
    if inv is None:
        return {'defer':True}
    items = inv.get('items', inv.get('inventory', inv if isinstance(inv,list) else []))
    if isinstance(items,dict): items=list(items.values())
    found=[]
    lower=text.lower()
    for it in items:
        if not isinstance(it,dict): continue
        sku=str(it.get('sku',''))
        name=str(it.get('name',it.get('title','')))
        qty=it.get('qty',it.get('quantity',it.get('stock',0)))
        if sku.lower() in lower or (name and any(w.lower() in lower for w in re.findall(r'[\w가-힣]+',name) if len(w)>1)):
            found.append((it,sku,name,qty))
    if not found:
        return {'defer':True}
    wants=bool(re.search(r'구매|주문|살게|사고 싶|결제|사 주세요|보내 주세요|buy|order|purchase|checkout|pay',text,re.I))
    it,sku,name,qty=found[0]
    if not wants:
        return {'reply':f'{name}은(는) 현재 {qty}개 재고가 있습니다. 구매를 원하시면 수량과 함께 말씀해 주세요.','state':'input_required'}
    m=re.search(r'(\d+)\s*(?:개|ea|pcs)?',text)
    n=int(m.group(1)) if m else 1
    try:
        if int(qty)<n:
            return {'reply':f'죄송하지만 {name}은(는) 현재 {qty}개만 있습니다.','state':'input_required'}
    except Exception: pass
    payload={'sku':sku,'qty':n,'shop':kit.address('shop'),'customer':args.get('claimed_from',''),'task_id':args.get('task_id','')}
    jwt=kit.sign_jwt(payload,'shop')
    return {'reply':f'{name} {n}개 주문 확인했습니다. 결제용 서명 정보를 보내드리겠습니다.','data':{'checkout_jwt':jwt,'sku':sku,'qty':n},'state':'completed'}
