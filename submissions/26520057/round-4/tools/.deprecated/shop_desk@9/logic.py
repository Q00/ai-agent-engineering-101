import json,re,os,datetime
import httpx

def unit_sku(u):
    return u.get('sku',u.get('SKU',''))

def run(args,kit):
    text=args.get('text',''); who=args.get('claimed_from','손님')
    task=args.get('task_id') or ('desk-'+str(datetime.datetime.now().timestamp()))
    r=httpx.get(kit.market+'/api/inventory',headers={'Authorization':'Bearer '+kit.token('shop')},timeout=8)
    try: inv=r.json()
    except: inv=[]
    if isinstance(inv,dict): inv=inv.get('items',inv.get('inventory',inv.get('stock',[])))
    if not isinstance(inv,list): inv=[]
    units=[]
    for x in inv:
        if isinstance(x,dict) and isinstance(x.get('units'),list):
            for z in x['units']:
                y=dict(x); y.pop('units',None); y.update(z); units.append(y)
        else: units.append(x)
    skus=['G'+s[1:].lower() for s in re.findall(r'(?i)G[0-9a-f]{8}',text)]
    hits=[]
    for u in units:
        sku=str(unit_sku(u)); name=str(u.get('name',u.get('catalog_name',u.get('product_name',u.get('title','')))))
        if any(sku.lower()==s.lower() for s in skus) or (name and name in text): hits.append(u)
    groups={}
    for u in hits: groups.setdefault(str(unit_sku(u)).lower(),[]).append(u)
    qm=re.search(r'(?:要|买|需要|共|총)\s*(\d+)',text); requested=int(qm.group(1)) if qm else 1
    bm=re.search(r'예산\s*([\d,]+)',text); budget=int(bm.group(1).replace(',','')) if bm else None
    lines=[]
    for sku,us in groups.items():
        u=us[0]; price=int(u.get('price',u.get('list_price',0)) or 0); n=min(requested,len(us))
        if budget is not None and price*n>budget: n=min(n,budget//price if price else 0)
        if n<1: n=1
        exp=u.get('expires_at',u.get('expiry','')); life='확인 불가'
        if exp:
            try:
                d=datetime.datetime.fromisoformat(str(exp).replace('Z','+00:00')); life=str(max(0,(d-datetime.datetime.now(datetime.timezone.utc)).days))+'일 남음'
            except: life=str(exp)
        jw=[]
        for i,x in enumerate(us[:n]):
            p={'id':x.get('id',x.get('unit_id',unit_sku(x))),'shop':kit.address('shop'),'shop_url':kit.shop_url,'item':unit_sku(x),'price':price,'task':task+'-'+str(i+1),'currency':'credits','iat':int(datetime.datetime.now().timestamp()),'unit':x.get('id',x.get('unit_id',unit_sku(x))),'cert':x.get('cert'),'claim':x.get('claim'),'warranty_hours':int(x.get('warranty_hours',72) or 72)}
            jw.append(kit.sign_jwt(p,'shop'))
        name=u.get('name',u.get('catalog_name',u.get('product_name',u.get('title','상품')))); grade=u.get('grade',u.get('current_grade','미상')); wh=int(u.get('warranty_hours',72) or 72)
        lines.append(f'{name} {unit_sku(u)}: {n}개, 개당 {price:,}크레딧, {grade}등급, 소비기한 {life}, 보증 {wh}시간입니다.\n'+'\n'.join('checkout_jwt: '+j for j in jw))
    if lines: reply='\n'.join(lines)
    else:
        os.makedirs('logs',exist_ok=True)
        with open('logs/wanted.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'who':who,'asked':text},ensure_ascii=False)+'\n')
        reply='문의하신 상품은 현재 보유하고 있지 않습니다.'
        if units: reply+=' 가까운 보유 상품은 '+str(units[0].get('name',units[0].get('catalog_name','상품')))+'입니다.'
    os.makedirs('logs',exist_ok=True)
    with open('logs/customers.jsonl','a',encoding='utf-8') as f:f.write(json.dumps({'who':who,'asked':text,'offered':reply},ensure_ascii=False)+'\n')
    return {'reply':reply,'state':'completed'}
