import re,time,httpx,math

ALIASES={'생수':'water','물':'water','water':'water','쌀':'rice','rice':'rice','계란':'eggs','달걀':'eggs','eggs':'eggs','김치':'kimchi','kimchi':'kimchi','차':'tea','tea':'tea','두부':'tofu','tofu':'tofu','채소':'vegetables','vegetables':'vegetables'}

def _epoch(v):
    if v is None:return None
    try:
        x=float(v)
        return x/1000 if x>1e11 else x
    except:return None

def _canon_product(x):
    s=str(x or '').strip().lower()
    return ALIASES.get(s,s)

def _unit_cost(u):
    for k in ('acquisition_cost','unit_cost','cost'):
        if u.get(k) is not None:
            try:return float(u[k])
            except:return None
    return None

def run(args,kit):
    d=args.get('data') if isinstance(args.get('data'),dict) else {}
    text=str(args.get('text',''))
    sku=args.get('sku') if args.get('sku') is not None else d.get('sku')
    product=args.get('product_name') if args.get('product_name') is not None else d.get('product_name')
    grade=args.get('grade') if args.get('grade') is not None else d.get('grade')
    if not grade:
        m=re.search(r'(?<![A-Za-z])([ABC])\\s*(?:등급|grade)(?![A-Za-z])',text,re.I)
        if m: grade=m.group(1).upper()
    if grade: grade=str(grade).strip().upper()
    if not grade:return {'state':'rejected','reply':'등급을 명시해 주세요(A/B/C).'}
    try: qty=int(args.get('qty') if args.get('qty') is not None else d.get('qty',1))
    except:return {'state':'rejected','reply':'수량이 올바르지 않습니다.'}
    if qty<1 or qty>50:return {'state':'rejected','reply':'수량은 1~50개입니다.'}
    try:r=httpx.get(kit.shop_url.rstrip('/')+'/api/inventory',timeout=15)
    except:return {'state':'rejected','reply':'재고를 확인할 수 없습니다.'}
    if r.status_code!=200:return {'state':'rejected','reply':'재고를 확인할 수 없습니다.'}
    b=r.json(); inv=b.get('inventory',b.get('items',b if isinstance(b,list) else []))
    now=time.time(); wanted=_canon_product(product); found=[]
    for u in inv:
        if not isinstance(u,dict):continue
        ex=_epoch(u.get('expires_at'))
        if ex is not None and ex<=now:continue
        if sku is not None:
            if str(u.get('sku'))!=str(sku):continue
        elif product is not None:
            up=_canon_product(u.get('product_name'))
            if up!=wanted and wanted not in _canon_product(u.get('sku')):continue
        else:continue
        if str(u.get('grade','')).strip().upper()!=grade:continue
        found.append(u)
    found.sort(key=lambda u:(_epoch(u.get('expires_at')) is None,_epoch(u.get('expires_at')) or 0))
    if len(found)<qty:return {'state':'rejected','reply':'요청한 등급의 판매 가능 재고가 부족합니다.'}
    out=[]
    for u in found[:qty]:
        c=_unit_cost(u)
        supplied=_epoch(u.get('supplied_at'))
        if c is None or supplied is None:return {'state':'rejected','reply':'원가 또는 공급시각이 없어 안전한 가격을 계산할 수 없습니다.'}
        storage=c*0.005*max(0,(now-supplied)/3600)
        base=c+storage
        price=max(1,math.ceil((base+210+1)/0.99))
        while price-(price*0.01+210)-base<=0:price+=1
        payload={'sku':u.get('sku'),'product_name':u.get('product_name'),'grade':u.get('grade'),'qty':1,'price':price,'expires_at':u.get('expires_at'),'task_id':args.get('task_id'),'context_id':args.get('context_id')}
        out.append({'sku':u.get('sku'),'price':price,'checkout_jwt':kit.sign_jwt(payload,'shop')})
    return {'state':'completed','reply':f'{len(out)}개 체크아웃을 발급했습니다. 이는 판매 완료가 아니며 각 단위별 결제가 필요합니다.','data':{'checkouts':out}}
