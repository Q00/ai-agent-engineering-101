import httpx, uuid, time, re, datetime

def expired(u):
    x=u.get('expires_at',u.get('expiry',u.get('expiration')))
    if not x:return False
    try:return (float(x) if isinstance(x,(int,float)) else datetime.datetime.fromisoformat(str(x).replace('Z','+00:00')).timestamp())<time.time()
    except:return False

def run(args,kit):
    data=args.get('data') or {}; text=str(args.get('text') or '')+' '+(' '.join(str(v) for v in data.values()) if isinstance(data,dict) else '')
    sku=data.get('sku') if isinstance(data,dict) else None; grade=data.get('grade') if isinstance(data,dict) else None
    m=re.search(r'([ABC])\s*등급',text,re.I)
    grade=(m.group(1).upper() if m and not grade else grade)
    try:qty=max(1,int(data.get('qty',data.get('quantity',1))))
    except:qty=1
    if kit.testing: units=[{'sku':'water_c','name':'생수','unit':'병','grade':'C','cert':'cert-water-c','cost':2500,'expires_at':time.time()+86400,'qty':3}]
    else:
        r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15);r.raise_for_status();units=r.json()['units']
    aliases={'생수':['water','water_c','bottled_water'],'물':['water','water_c'],'쌀':['rice'],'계란':['egg','eggs'],'김치':['kimchi'],'차':['tea'],'두부':['tofu']}
    found=[]
    for u in units:
        if expired(u) or int(u.get('qty',u.get('quantity',u.get('stock',0))) or 0)<qty:continue
        hay=(str(u.get('sku',''))+' '+str(u.get('name',u.get('product_name','')))).lower()
        ok=bool(sku and sku.lower() in hay) or any(k in text and any(v in hay for v in vs) for k,vs in aliases.items())
        if ok and (not grade or str(u.get('grade','')).upper()==str(grade).upper()):found.append(u)
    if not found:return {'state':'rejected','reply':'요청하신 상품·등급·수량의 유효한 재고를 찾지 못했습니다.'}
    u=found[0];cost=float(u.get('cost',u.get('unit_cost',u.get('wholesale_cost',0))));fee=float(u.get('fee',u.get('selling_fee',0)))+float(u.get('storage_fee',0));price=int(args.get('price') or u.get('price') or cost+fee+max(1,cost*.05));price=max(price,int(cost+fee+1))
    payload={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':u['grade'],'cert':u['cert']}
    return {'state':'completed','reply':f"{u.get('name',u['sku'])} {u['grade']}등급 {qty}개를 {price}크레딧에 구매하실 수 있습니다.",'data':{'checkout_jwt':kit.sign_jwt(payload,'shop')}}
