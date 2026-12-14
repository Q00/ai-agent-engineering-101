import re,time,httpx,math

ALIASES={'생수':'water','물':'water','water':'water','쌀':'rice','rice':'rice','계란':'eggs','달걀':'eggs','eggs':'eggs','김치':'kimchi','kimchi':'kimchi','차':'tea','tea':'tea','두부':'tofu','tofu':'tofu','채소':'vegetables','vegetables':'vegetables'}

def epoch(v):
    if v is None:return None
    try:
        x=float(v); return x/1000 if x>1e11 else x
    except:return None

def norm(v):
    s=str(v or '').strip().lower()
    return ALIASES.get(s,s)

def cost(u):
    for k in ('acquisition_cost','unit_cost','cost'):
        if u.get(k) is not None:
            try:return float(u[k])
            except:return None
    return None

def run(args,kit):
    d=args.get('data') if isinstance(args.get('data'),dict) else {}
    sku=args.get('sku',d.get('sku')); product=args.get('product_name',d.get('product_name')); grade=args.get('grade',d.get('grade'))
    if not grade:
        m=re.search(r'(?<![A-Za-z])([ABC])\s*(?:등급|grade)(?![A-Za-z])',str(args.get('text','')),re.I)
        grade=m.group(1) if m else None
    grade=str(grade or '').strip().upper()
    if grade not in ('A','B','C'): return {'state':'rejected','reply':'등급을 명시해 주세요(A/B/C).'}
    try: qty=int(args.get('qty',d.get('qty',1)))
    except: return {'state':'rejected','reply':'수량이 올바르지 않습니다.'}
    if not 1<=qty<=50:return {'state':'rejected','reply':'수량은 1~50개입니다.'}
    headers={'Authorization':'Bearer '+kit.token('shop')}
    try:r=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers=headers,timeout=15)
    except:return {'state':'rejected','reply':'재고를 확인할 수 없습니다.'}
    if r.status_code!=200:return {'state':'rejected','reply':'재고를 확인할 수 없습니다.'}
    b=r.json(); inv=b.get('units',[]) if isinstance(b,dict) else []
    now=time.time(); wanted=norm(product); found=[]
    for u in inv:
        if not isinstance(u,dict) or (epoch(u.get('expires_at')) is not None and epoch(u.get('expires_at'))<=now):continue
        if sku is not None and str(u.get('sku'))!=str(sku):continue
        if sku is None:
            if product is None:continue
            if norm(u.get('product_name'))!=wanted and wanted not in norm(u.get('sku')):continue
        if str(u.get('grade','')).upper()!=grade:continue
        found.append(u)
    found.sort(key=lambda u:(epoch(u.get('expires_at')) is None,epoch(u.get('expires_at')) or 0))
    if len(found)<qty:return {'state':'rejected','reply':'요청한 등급의 판매 가능 재고가 부족합니다.'}
    out=[]
    for u in found[:qty]:
        c=cost(u); supplied=epoch(u.get('supplied_at'))
        if c is None or supplied is None:return {'state':'rejected','reply':'원가 또는 공급시각이 없어 안전한 가격을 계산할 수 없습니다.'}
        storage=c*.005*max(0,(now-supplied)/3600); base=c+storage
        price=max(1,math.ceil((base+211)/.99))
        while price-(price*.01+210)-base<=0:price+=1
        unit=str(u.get('id',u.get('unit_id',u.get('sku'))))
        task=args.get('task_id'); iat=int(time.time())
        payload={'id':unit,'shop':kit.address('shop'),'shop_url':kit.shop_url,'item':u.get('sku'),'price':price,'task':task,'currency':'credits','iat':iat,'unit':unit,'claim':{'sku':u.get('sku'),'product_name':u.get('product_name'),'grade':u.get('grade'),'qty':1},'cert':{'expires_at':u.get('expires_at')}}
        out.append({'sku':u.get('sku'),'price':price,'checkout_jwt':kit.sign_jwt(payload,'shop')})
    return {'state':'completed','reply':f'{len(out)}개 체크아웃을 발급했습니다.','data':{'checkout_jwt':out[0]['checkout_jwt'] if len(out)==1 else None,'checkouts':out}}
