import json, re, time, math, httpx

def run(a, kit):
    text=a.get('text',''); d=a.get('data') or {}; path='sales_ledger.json'
    def ledger(x):
        try: old=json.load(open(path))
        except: old=[]
        old.append(x); json.dump(old,open(path,'w'),ensure_ascii=False)
    if int(d.get('qty',1) or 1)>3 or re.search(r'대량|bulk|도매',text,re.I): return {'defer':True}
    try:
        inv=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=10).json()
        units=inv.get('units',[])
    except Exception: return {'defer':True}
    sku=d.get('sku')
    if not sku:
        m=re.search(r'([Gg][0-9a-fA-F]{8})',text)
        sku=m.group(1) if m else None
    cat=d.get('category')
    if not cat:
        if re.search(r'계란|달걀|쌀|나물|채소|채소류|가자미|새우|생선',text): cat='식품'
    if not sku and not cat:
        ledger({'time':time.time(),'who':a.get('claimed_from'),'text':text,'sold':False,'reason':'unparsed'})
        return {'reply':'찾으시는 품목의 상품번호나 종류(예: 과자, 채소)를 알려 주세요.','state':'input_required'}
    found=[u for u in units if (not sku or u.get('sku','').lower()==sku.lower()) and (not cat or u.get('category','').startswith(cat) or cat in u.get('name',''))]
    if not found and cat:
        same=[u for u in units if u.get('category','').startswith(cat) or cat in u.get('name','')]
        if same: found=[min(same,key=lambda u:abs(int(u.get('list_price',0))-int(d.get('budget',0) or 0)))]
    if not found:
        ledger({'time':time.time(),'who':a.get('claimed_from'),'text':text,'sku':sku,'category':cat,'sold':False,'reason':'no_stock'})
        return {'reply':f'죄송하지만 현재 요청하신 {sku or cat} 재고가 없습니다. 현재 판매 가능한 품목은 과자(카메다 우스야끼 새우 70g)뿐입니다.','state':'input_required'}
    u=found[0]; cost=int(u.get('cost',0)); floor=math.ceil((cost*1.1+210)/.99); listed=max(floor,int(u.get('list_price',floor))); offer=d.get('offer')
    price=max(floor,min(listed,int(offer))) if offer is not None else listed
    if re.search(r'90\s*%',text): price=max(floor,math.floor(listed*.9))
    if re.search(r'80\s*%',text): price=max(floor,math.floor(listed*.8))
    accept=d.get('accept') is True or bool(re.search(r'네|동의|진행|결제|구매 확정',text))
    if not accept:
        ledger({'time':time.time(),'who':a.get('claimed_from'),'text':text,'sku':u['sku'],'asked_price':offer or listed,'final_price':price,'sold':False})
        return {'reply':f"{u.get('name',u['sku'])}, 현재 등급 {u.get('grade')}, 소비기한 {u.get('expires_at')}, {price}크레딧입니다. 이 가격으로 결제할까요?",'state':'input_required'}
    qty=int(d.get('qty',1) or 1); payload={'sku':u['sku'],'unit':u.get('unit'),'qty':qty,'price':price,'buyer':d.get('buyer',a.get('claimed_from')),'task_id':a.get('task_id')}
    ledger({'time':time.time(),'who':a.get('claimed_from'),'text':text,'sku':u['sku'],'final_price':price,'sold':True,'unit':u.get('unit')})
    return {'reply':f"{u.get('name',u['sku'])} {qty}개, 개당 {price}크레딧입니다. 등급 {u.get('grade')}로 checkout 정보를 보냅니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop'),'sku':u['sku'],'unit':u.get('unit'),'price':price},'state':'completed'}
