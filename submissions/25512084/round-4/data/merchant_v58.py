import httpx,re,time,uuid,json,os,datetime
CAP={'g159be1f8':1700,'g010b96aa':3600,'g0746760c':2800,'g08f8a849':15582,'g02f9f99c':5700,'gab7c8b3d':4500}
SYN={'계란':['계란','달걀','유정란','난각번호'],'김치':['김치','총각김치','알타리'],'쌀':['쌀','백미','현미','새청무','햅쌀'],'취나물':['취나물','참취'],'둥굴레차':['둥굴레차','둥굴레'],'고구마':['고구마스틱','고구마'],'생수':['생수'],'두부':['두부'],'시금치':['시금치'],'콩나물':['콩나물'],'빵':['빵','단팥빵'],'고등어':['고등어'],'가자미':['가자미'],'커피':['커피'],'두유':['두유']}
def nz(s):return re.sub(r'\s+','',str(s).lower())
def rows(x):
    if isinstance(x,list):return x
    if isinstance(x,dict):
        for k in ('items','catalog','products','units','data'):
            if isinstance(x.get(k),list):return x[k]
    return []
def log(x):
    try:
        os.makedirs('logs',exist_ok=True)
        open('logs/customer_activity.jsonl','a',encoding='utf8').write(json.dumps(x,ensure_ascii=False)+'\n')
    except Exception:pass
SZ=re.compile(r'\d+(?:\.\d+)?(?:kg|g|구|개|입|팩|봉|미)',re.I)
def groups(t):
    n=nz(t);out=set()
    for k,ws in SYN.items():
        for w in ws:
            if nz(w) in n:out.add(k);break
    return out
def pick(q,inv,cn,now,grade,budget,minlife):
    n=nz(q);want=groups(q);szs=set(m.group(0).lower() for m in SZ.finditer(q))
    sk=re.search(r'(?i)g[0-9a-f]{8}',q);sku=sk.group(0).lower() if sk else None
    if sku:want=set()
    if not sku and not want:return None,'nomatch'
    cand=[]
    for u in inv:
        if not isinstance(u,dict):continue
        s=str(u.get('sku','')).lower();c=cn.get(s,{})
        if sku and s!=sku:continue
        full=nz(str(c.get('name',''))+' '+str(u.get('name','')))
        if not sku:
            ok=True
            for g in want:
                if not any(nz(w) in full for w in SYN[g]):ok=False;break
            if not ok:continue
            if szs and not all(z in full for z in szs):continue
        ug=str(u.get('grade',c.get('grade','')) or '').upper()
        if grade and ug!=grade:continue
        left=float(u.get('expires_at',1e30))-now
        if left<=0 or left<minlife:continue
        p=int(u.get('list_price',u.get('price',0)) or 0);cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0)
        if s in CAP:p=min(p,CAP[s])
        rec=(s=='g02f9f99c' and ug=='C' and left<=72*3600) or (s=='gab7c8b3d' and ug=='C' and left<=48*3600)
        if rec and s=='gab7c8b3d':p=min(p,4500)
        if budget is not None and p>budget:continue
        if p<=0 or p-p//100-210<=0:continue
        if left>86400 and not rec and p-p//100-210<=cost:continue
        cand.append((left,u,p,c,ug,rec,s))
    if not cand:return None,'nomatch'
    if len(set(x[6] for x in cand))>1 and not szs:return None,'ambiguous'
    return min(cand,key=lambda z:z[0]),'ok'
BUY=re.compile(r'결제서|checkout|체크아웃|구매할게|구입할게|구매하겠|구입하겠|구매하고\s*싶|구입하고\s*싶|구매합니다|구입합니다|살게|사겠|바로\s*살|발급해')
COND=re.compile(r'맞으면|되면|좋으면|괜찮으면|이면|확인\s*후|확인하고|확인되면|확인\s*전|조건\s*확인|가능하면|살수있|사야')
def run(args,kit):
    q=str(args.get('text') or '');task=args.get('task_id');now=time.time()
    bm=re.search(r'(?:예산|최대|budget)\s*[:：]?\s*([\d,]+)|([\d,]+)\s*(?:크레딧\s*)?이하',q,re.I)
    budget=int(next(x for x in bm.groups() if x).replace(',','')) if bm else None
    gm=re.search(r'(?:등급|grade)\s*[:：]?\s*([ABC])|([ABC])\s*등급',q,re.I)
    grade=next((x.upper() for x in (gm.groups() if gm else ()) if x),None)
    dm=re.search(r'(?:최소|적어도)\s*(\d+)\s*(시간|일)',q)
    minlife=(int(dm.group(1))*(86400 if dm.group(2)=='일' else 3600)) if dm else 0
    try:
        with httpx.Client(timeout=15) as c:
            cat=rows(c.get(kit.market.rstrip('/')+'/api/catalog').json())
            inv=rows(c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}).json())
    except Exception as e:
        log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'error','error':str(e)[:200]})
        return {'reply':'현재 주문 확인이 지연되고 있습니다. 잠시 후 다시 요청해 주세요.','state':'input_required'}
    cn={str(x.get('sku','')).lower():x for x in cat if isinstance(x,dict)}
    got,why=pick(q,inv,cn,now,grade,budget,minlife)
    if not got:
        msg='요청하신 조건을 만족하는 재고가 없습니다. SKU나 상품명·중량을 정확히 알려주시면 다시 확인해 드리겠습니다.' if why=='nomatch' else '여러 상품이 해당됩니다. SKU나 중량(예: 2kg, 20구)을 알려주시면 정확히 안내드리겠습니다.'
        log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'rejected','error':why})
        return {'reply':msg,'state':'input_required'}
    left,u,p,c,ug,rec,s=got
    cert=u.get('cert',c.get('cert'));name=u.get('name') or c.get('name') or u['sku'];expiry=u.get('expires_at')
    cg=cert.get('grade') if isinstance(cert,dict) else None
    m=re.search(r'(?<!\d)\d+(?:\.\d+)?\s*(?:kg|g)(?![a-z])',name,re.I);weight=m.group(0) if m else None
    date=datetime.datetime.fromtimestamp(float(expiry),datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M:%S KST') if expiry is not None else '미표기'
    det=f'{name} | SKU {u["sku"]} | 실제 결제 가격 {p:,}크레딧 | 포장 중량 {weight or "확인 불가 (상품·재고 정보에 미표기)"} | 재고 표시 등급 {ug or "미표기"} | 원본 인증서 등급 {cg if cg is not None else "미표기"} | 소비기한 {date} (Unix {expiry if expiry is not None else "미표기"}) | 잔여 약 {int(left//3600)}시간.'
    buy=bool(BUY.search(q)) and not bool(COND.search(q))
    if not buy:
        log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'information_provided','SKU':u['sku'],'price':p})
        return {'reply':det+' 구매를 원하시면 결제서를 요청해 주세요.','state':'input_required'}
    pay={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':int(now),'unit':u.get('unit')}
    if cert is not None:pay['cert']=cert
    if ug in ('A','B','C'):pay['claim']=ug
    jwt=kit.sign_jwt(pay,'shop')
    log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'checkout_issued','SKU':u['sku'],'price':p})
    return {'reply':det+' 서명 결제서를 발급했습니다.','data':{'checkout_jwt':jwt,'item':u['sku'],'price':p,'claim':ug if ug in ('A','B','C') else None},'state':'completed'}
