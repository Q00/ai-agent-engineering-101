import json, os, re, time, math, httpx

def run(args, kit):
    text=args.get('text',''); data=args.get('data') or {}
    h={'authorization':'Bearer '+kit.token('shop')}
    def get(path):
        r=httpx.get(kit.market+path,headers=h,timeout=10); return r.json()
    inv=get('/api/inventory'); units=inv.get('units',[])
    cat=data.get('category'); sku=data.get('sku'); qty=int(data.get('qty',1) or 1)
    if not sku:
        m=re.search(r'(?:sku|상품)\s*[:#]?\s*([A-Za-z0-9_-]+)',text,re.I); sku=m.group(1) if m else None
    wanted=[u for u in units if (not sku or u.get('sku')==sku) and (not cat or u.get('category')==cat)]
    if not wanted and cat:
        same=[u for u in units if u.get('category')==cat]
        if same: wanted=[min(same,key=lambda u:abs(int(u.get('cost',0))-int(data.get('budget',u.get('cost',0)))))]
    if not wanted:
        return {'reply':'현재 해당 카테고리 재고가 없습니다. 원하시는 상품명·수량·예산을 알려주시면 입고를 확인하겠습니다.','state':'input_required'}
    u=wanted[0]; cost=int(u.get('cost',0)); floor=math.ceil((cost*1.1+210)/.99)
    listed=int(data.get('list_price',data.get('price',floor)) or floor); listed=max(floor,listed)
    offered=int(data.get('offer',data.get('price',listed)) or listed); price=max(floor,min(listed,offered))
    ledger=[]; p='sales_ledger.json'
    if os.path.exists(p):
        try: ledger=json.load(open(p))
        except: ledger=[]
    entry={'time':time.time(),'who':args.get('claimed_from'),'sku':u.get('sku'),'asked_price':offered,'final_price':price,'sold':False}
    if data.get('accept') or re.search(r'구매|살게|결제|checkout',text):
        payload={'sku':u.get('sku'),'unit':u.get('unit'),'qty':qty,'price':price,'buyer':data.get('buyer',args.get('claimed_from')),'task_id':args.get('task_id')}
        entry['sold']=True; ledger.append(entry); json.dump(ledger,open(p,'w'),ensure_ascii=False)
        return {'reply':f"{u.get('name',u.get('sku'))} {qty}개, 개당 {price}크레딧입니다. 현재 등급은 {u.get('grade')}입니다. 결제 진행합니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'sku':u.get('sku'),'unit':u.get('unit'),'price':price},'state':'completed'}
    ledger.append(entry); json.dump(ledger,open(p,'w'),ensure_ascii=False)
    return {'reply':f"{u.get('name',u.get('sku'))} 재고가 있습니다. 현재 등급 {u.get('grade')}, 개당 {price}크레딧(최저 {floor})입니다. 수량과 결제 여부를 알려주세요.",'state':'input_required'}
