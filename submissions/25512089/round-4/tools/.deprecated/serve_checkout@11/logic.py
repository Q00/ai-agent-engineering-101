import uuid,time,re,datetime
import httpx

NAMES={'g00b8acf0':'몽베스트 무라벨 생수 2L×6병 1팩','g08f8a849':'독도사랑 새청무 쌀 5kg','gab7c8b3d':'한계란 난각번호 1번 계란 무항생제 유정란 20구','g0746760c':'동서 둥굴레차 50T 60g'}
ALIASES={'g00b8acf0':['생수','물','몽베스트'],'g08f8a849':['쌀','새청무'],'gab7c8b3d':['계란','달걀','한계란'],'g0746760c':['둥굴레','둥굴레차','차']}
PRICES={'g00b8acf0':{'C':2850,'B':3100,'A':3300},'g08f8a849':{'C':9900,'B':10620,'A':11500},'gab7c8b3d':{'C':7500,'B':8400,'A':9000},'g0746760c':{'C':2900,'B':3206,'A':3500}}

def flatten(a):
    out={}
    if not isinstance(a,dict): return out
    for k,v in a.items():
        if k not in ('data','nested') and not isinstance(v,(dict,list)): out[k]=v
    for k in ('data','nested'):
        if isinstance(a.get(k),dict): out.update(flatten(a[k]))
    return out

def run(args,kit):
    a=flatten(args or {}); text=' '.join(str(a.get(k,'')) for k in ('text','message','sku','item','product','name','grade','claim')).strip(); low=text.lower()
    raw=str(a.get('sku') or a.get('item') or '').lower().strip()
    sku=raw if raw in NAMES else next((s for s,words in ALIASES.items() if any(w.lower() in low for w in words)), '')
    if not sku: return {'reply':'상품명 또는 SKU를 알려 주세요.','state':'input_required'}
    g=str(a.get('grade') or a.get('claim') or '').upper().strip()
    if g not in ('A','B','C'):
        m=re.search(r'(?<![A-Z])([ABC])\s*(?:등급|급)?',text,re.I); g=m.group(1).upper() if m else ''
    q=a.get('qty',a.get('quantity'))
    if q is None:
        m=re.search(r'(\d+)\s*(?:개|팩|병|세트)',text); q=m.group(1) if m else 1
    try:q=int(q)
    except:q=0
    if q<1 or q>50:return {'reply':'요청 수량은 1개부터 50개까지입니다.','state':'input_required'}
    try:
        if kit.testing:
            tg=g if g in ('A','B','C') else 'C'; units=[{'sku':sku,'unit':'test-'+str(i),'grade':tg,'expires_at':time.time()+3600} for i in range(q)]
        else:
            r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json().get('units',[])
    except Exception:return {'reply':'현재 재고 확인이 어렵습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
    now=time.time(); valid=[]
    for u in units:
        us=str(u.get('sku','')).lower(); ug=str(u.get('grade','')).upper(); ex=u.get('expires_at')
        if us!=sku or not u.get('unit') or ug not in ('A','B','C') or (g and ug!=g): continue
        try:
            if ex is not None and float(ex)<=now: continue
        except (TypeError,ValueError): continue
        valid.append(u)
    valid.sort(key=lambda u: float(u.get('expires_at')) if u.get('expires_at') is not None else float('inf'))
    if len(valid)<q:return {'reply':f'죄송합니다. {NAMES.get(sku,sku)} 판매 가능 재고는 {len(valid)}개입니다.','state':'input_required'}
    u=valid[0]; grade=str(u['grade']).upper(); price=PRICES.get(sku,{}).get(grade)
    if price is None:return {'reply':'해당 상품의 판매 가격을 확인 중입니다.','state':'input_required'}
    p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':grade}
    if u.get('cert'):p['cert']=u['cert']
    jwt=kit.sign_jwt(p,'shop'); ex=u.get('expires_at')
    exp='미확인'
    if ex is not None:
        try: exp=datetime.datetime.fromtimestamp(float(ex),datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST')
        except: pass
    return {'reply':f'안녕하세요! {NAMES.get(sku,sku)}({sku}) {grade}등급 {price:,}크레딧, 소비기한 {exp}입니다. 정산 전 판매 완료가 아닙니다.','data':{'checkout_jwt':jwt},'state':'completed'}
