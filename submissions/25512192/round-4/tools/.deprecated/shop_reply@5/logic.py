import httpx,re

def run(args,kit):
    text=str(args.get('text',''))
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
        if r.status_code>=300:return {'defer':True}
        raw=r.json()
    except Exception:return {'defer':True}
    items=raw.get('units',raw.get('items',raw.get('inventory',raw if isinstance(raw,list) else [])))
    if isinstance(items,dict):items=list(items.values())
    groups={}
    for x in items:
        if not isinstance(x,dict):continue
        sku=str(x.get('sku',''));name=str(x.get('name',x.get('title','')))
        if not sku or not name:continue
        g=groups.setdefault(sku,{'sku':sku,'name':name,'qty':0,'grades':[],'price':x.get('price',x.get('selling_price'))})
        g['qty']+=1
        if x.get('grade'):g['grades'].append(str(x['grade']))
    low=text.lower();found=[]
    for g in groups.values():
        if g['sku'].lower() in low or any(len(w)>1 and w.lower() in low for w in re.findall(r'[A-Za-z0-9가-힣]+',g['name'])):found.append(g)
    if not found:return {'defer':True}
    g=found[0]; buy=bool(re.search(r'구매|주문|살게|사고 싶|결제|사 주세요|보내 주세요|buy|order|purchase|checkout|pay',text,re.I))
    reply=f"{g['name']}은(는) 현재 {g['qty']}개 재고가 있습니다"
    if g['grades']:reply+=f" (등급 {','.join(sorted(set(g['grades'])))})"
    if g['price'] is not None:reply+=f", 판매가는 {g['price']}크레딧입니다"
    if not buy:return {'reply':reply+'. 구매하실 수량을 말씀해 주세요.','state':'input_required'}
    m=re.search(r'(\d+)\s*(?:개|ea|pcs)?',text,re.I);n=int(m.group(1)) if m else 1
    if n<1 or n>g['qty']:return {'reply':f"죄송하지만 현재 {g['qty']}개만 있습니다.",'state':'input_required'}
    p={'sku':g['sku'],'qty':n,'shop':kit.address('shop'),'customer':args.get('claimed_from',''),'task_id':args.get('task_id','')}
    return {'reply':f"{g['name']} {n}개 주문 확인했습니다. 결제용 서명 정보를 보내드리겠습니다.",'data':{'checkout_jwt':kit.sign_jwt(p,'shop'),'sku':g['sku'],'qty':n},'state':'completed'}
