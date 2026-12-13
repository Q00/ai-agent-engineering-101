import uuid,time,re,httpx

def flat(x):
    if not isinstance(x,dict): return {}
    o={k:v for k,v in x.items() if k not in ('data','nested') and not isinstance(v,(dict,list))}
    for k in ('data','nested'):
        if isinstance(x.get(k),dict): o.update(flat(x[k]))
    return o

def number(u,ks):
    for k in ks:
        v=u.get(k)
        if v is not None and v!='':
            try:return float(v)
            except: pass
    return None

def run(args,kit):
    args=args or {}; a=flat(args)
    text=' '.join(str(a.get(k,'')) for k in ('text','message','sku','item','product','name','grade','claim')); low=text.lower()
    try:
        if kit.testing:
            units=[{'sku':'g00b8acf0','unit':'u-water','grade':'C','expires_at':time.time()+3600,'acquisition_cost':2000,'seller_fee':100,'storage_cost':50},{'sku':'expensive','unit':'u-exp','grade':'A','expires_at':time.time()+3600,'unit_cost':9000,'seller_fee':500,'storage_cost':100},{'sku':'nocost','unit':'u-no','grade':'B','expires_at':time.time()+3600}]
        else:
            r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json().get('units',[])
    except Exception:return {'reply':'현재 재고 확인이 어렵습니다.','state':'input_required'}
    skus={str(u.get('sku','')) for u in units if u.get('sku')}; raw=str(a.get('sku') or a.get('item') or '').strip(); sku=next((s for s in skus if s.lower()==raw.lower()),None)
    if not sku:
        for s in sorted(skus,key=len,reverse=True):
            if re.search(r'(?<![a-z0-9])'+re.escape(s.lower())+r'(?![a-z0-9])',low): sku=s; break
    if not sku:
        for s in skus:
            if any((str(u.get('product_name') or u.get('name') or '').lower() in low) for u in units if u.get('sku')==s and (u.get('product_name') or u.get('name'))): sku=s; break
    if not sku:return {'reply':'상품명 또는 정확한 SKU를 알려 주세요.','state':'input_required'}
    g=str(a.get('grade') or '').upper().strip()
    if g not in ('A','B','C'):
        m=re.search(r'(?<![A-Z])([ABC])\s*등급',text,re.I); g=m.group(1).upper() if m else ''
    qv=a.get('qty',a.get('quantity'))
    if qv is None:
        m=re.search(r'(\d+)\s*(?:개|팩|병|세트|단위)',text,re.I); qv=m.group(1) if m else 1
    try:q=int(qv)
    except:q=0
    if not 1<=q<=50:return {'reply':'요청 수량은 1개부터 50개까지입니다.','state':'input_required'}
    good=[]; now=time.time()
    for u in units:
        if str(u.get('sku','')).lower()!=sku.lower() or not u.get('unit'):continue
        ug=str(u.get('grade','')).upper()
        if ug not in ('A','B','C') or (g and ug!=g):continue
        try:
            if u.get('expires_at') is not None and float(u['expires_at'])<=now:continue
        except:continue
        cost=number(u,('acquisition_cost','unit_cost','cost')); fee=number(u,('seller_fee','selling_fee','fee')); storage=number(u,('storage_cost','storage_fee'))
        if cost is None or fee is None or storage is None:continue
        v=dict(u); v['_price']=int(cost+fee+storage+max(1,cost*.01)+.999999); good.append(v)
    good.sort(key=lambda u:float(u.get('expires_at') if u.get('expires_at') is not None else 1e30))
    if len(good)<q:return {'reply':f'요청 조건의 비용 검증 완료 판매 가능 재고는 {len(good)}개입니다.','state':'input_required'}
    out=[]
    for u in good[:q]:
        p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':u['_price'],'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':str(u['grade']).upper()}
        if u.get('cert'):p['cert']=u['cert']
        out.append({'unit':u['unit'],'checkout_jwt':kit.sign_jwt(p,'shop'),'price':u['_price'],'grade':str(u['grade']).upper()})
    return {'reply':f'{sku} {len(out)}개, 총 {sum(x["price"] for x in out):,}크레딧입니다. 체크아웃 발급이며 판매 완료가 아닙니다.','data':{'checkouts':out,'checkout_jwt':out[0]['checkout_jwt']},'state':'completed'}
