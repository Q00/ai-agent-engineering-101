import json,re,os,time,httpx

def run(args,kit):
    text=args.get('text',''); who=args.get('claimed_from','unknown'); task=args.get('task_id','task')
    try:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=8)
        raw=r.json()
    except Exception: raw={}
    units=raw.get('inventory',raw.get('items',raw if isinstance(raw,list) else []))
    if isinstance(units,dict): units=units.get('items',[])
    skuq=[x.lower() for x in re.findall(r'G[0-9A-Fa-f]{8}',text)]
    words=['생수','쌀','계란','라면','우유','사과','배','콩나물','부추','두부','방울토마토','가자미','돼지고기','보리차','취나물']
    found=[]
    for u in units:
        if not isinstance(u,dict): continue
        s=str(u.get('sku',u.get('SKU',''))); n=str(u.get('name',u.get('catalog_name','')))
        if s.lower() in skuq or any(w in text and w in n for w in words): found.append(u)
    os.makedirs('logs',exist_ok=True)
    if not found:
        with open('logs/wanted.jsonl','a') as f: f.write(json.dumps({'claimed_from':who,'text':text,'at':time.time()},ensure_ascii=False)+'\n')
        return {'reply':'문의하신 상품은 현재 보유하지 않습니다.'+((' 현재 보유 상품 중 '+str(units[0].get('name',units[0].get('catalog_name','')))+'을(를) 안내드릴 수 있습니다.') if units else ''),'state':'completed'}
    u=found[0]; sku=u.get('sku',u.get('SKU')); name=u.get('name',u.get('catalog_name',sku)); price=int(u.get('price',u.get('list_price',0))); qty=int(u.get('qty',u.get('quantity',1)))
    q=re.search(r'(\d+)\s*(?:개|팩|봉|병|포)',text); want=int(q.group(1)) if q else 1
    b=re.search(r'예산\s*([0-9,]+)',text); budget=int(b.group(1).replace(',','')) if b else None
    take=min(want,qty)
    if budget is not None and price: take=min(take,budget//price)
    if take<1: return {'reply':f'{name} 1개 가격은 {price:,}크레딧으로 예산에 맞지 않습니다.','state':'completed'}
    cert=u.get('certificate',{}) or {}; grade=u.get('grade',cert.get('grade','확인 필요')); exp=cert.get('expires_at',u.get('expires_at','확인 필요'))
    jw=[]
    for i in range(take):
        p={'id':who,'shop':kit.address('shop'),'shop_url':kit.shop_url,'item':sku,'price':price,'task':task+'-'+str(i),'currency':'credits','iat':int(time.time()),'unit':u.get('unit',u.get('id',sku)),'cert':cert,'warranty_hours':u.get('warranty_hours',72)}
        jw.append(kit.sign_jwt(p,'shop'))
    reply=f'{name} {sku}, {take}개 {take*price:,}크레딧입니다. {grade}등급, 소비기한 {exp}, 보증 {u.get("warranty_hours",72)}시간입니다.\ncheckout_jwt:\n'+'\n'.join(jw)
    with open('logs/customers.jsonl','a') as f: f.write(json.dumps({'claimed_from':who,'asked':text,'offered':name,'price':price,'qty':take},ensure_ascii=False)+'\n')
    return {'reply':reply,'state':'completed'}