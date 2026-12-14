import uuid,time,re,datetime
import httpx
NAMES={'g00b8acf0':'몽베스트 무라벨 생수 2L×6병 1팩','g08f8a849':'독도사랑 새청무 쌀 5kg','gab7c8b3d':'한계란 난각번호 1번 계란 무항생제 유정란 20구','g0746760c':'동서 둥굴레차 50T 60g'}
ALIASES={'g00b8acf0':['생수','물','몽베스트'],'g08f8a849':['쌀','새청무'],'gab7c8b3d':['계란','달걀','한계란'],'g0746760c':['둥굴레','둥굴레차','차']}
PRICES={'g00b8acf0':{'C':2850,'B':3100,'A':3300},'g08f8a849':{'C':9900,'B':10620,'A':11500},'gab7c8b3d':{'C':7500,'B':8400,'A':9000},'g0746760c':{'C':2900,'B':3206,'A':3500}}
def run(args,kit):
    args=args or {}; d=args.get('data') if isinstance(args.get('data'),dict) else {}; nd=d.get('data') if isinstance(d.get('data'),dict) else {}; v={**nd,**d,**args}
    text=' '.join(str(v.get(k,'')) for k in ('text','message','sku','item','product','name','grade','claim')); low=text.lower(); raw=str(v.get('sku') or '').lower(); sku=raw if raw in NAMES else next((s for s,a in ALIASES.items() if any(x in low for x in a)),'')
    if not sku:return {'reply':'상품명 또는 SKU를 알려 주세요.','state':'input_required'}
    g=str(v.get('grade') or v.get('claim') or '').upper(); m=re.search(r'(?<![A-Za-z])([ABC])\s*(?:등급|급)?',text,re.I)
    if g not in ('A','B','C'):g=m.group(1).upper() if m else ''
    try: q=int(v.get('qty') or v.get('quantity') or ((re.search(r'(\d+)\s*(?:개|팩|병)',text) or [None,1])[1]))
    except:q=1
    if q<1 or q>50:return {'reply':'요청 수량은 1개부터 50개까지입니다.','state':'input_required'}
    try:
        if kit.testing:
            tg=g if g in PRICES[sku] else next(iter(PRICES[sku])); units=[{'sku':sku,'unit':'test-unit','grade':tg,'expires_at':time.time()+3600} for _ in range(q)]
        else:
            r=httpx.get(kit.market+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')},timeout=15); r.raise_for_status(); units=r.json().get('units',[])
    except Exception:return {'reply':'현재 재고 확인이 어렵습니다. 잠시 후 다시 문의해 주세요.','state':'input_required'}
    now=time.time(); valid=[u for u in units if str(u.get('sku','')).lower()==sku and u.get('unit') and (u.get('expires_at') is None or float(u['expires_at'])>now) and u.get('grade') in PRICES[sku] and (not g or u.get('grade')==g)]
    if len(valid)<q:return {'reply':f'죄송합니다. {NAMES[sku]} 판매 가능 재고는 {len(valid)}개입니다.','state':'input_required'}
    valid.sort(key=lambda u:u.get('expires_at') or float('inf')); u=valid[0]; grade=u['grade']; price=PRICES[sku][grade]; p={'id':str(uuid.uuid4()),'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':price,'task':str(args.get('task_id') or uuid.uuid4()),'currency':'credits','iat':int(time.time()),'unit':u['unit'],'claim':grade}
    if u.get('cert'):p['cert']=u['cert']
    jwt=kit.sign_jwt(p,'shop'); ex=u.get('expires_at'); exp=datetime.datetime.fromtimestamp(float(ex),datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M KST') if ex else '미확인'
    return {'reply':f'안녕하세요! {NAMES[sku]}({sku}) {grade}등급 {price:,}크레딧, 소비기한 {exp}입니다. 정산 전 판매 완료가 아닙니다.','data':{'checkout_jwt':jwt},'state':'completed'}
