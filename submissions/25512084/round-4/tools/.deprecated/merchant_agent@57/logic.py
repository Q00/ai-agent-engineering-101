import httpx,re,time,uuid,json,os,datetime
AL={'water':['생수','물'],'sprouts':['콩나물'],'eggs':['계란','달걀','egg'],'bread':['빵','단팥빵'],'kimchi':['김치','총각김치'],'spinach':['시금치'],'tofu':['두부'],'sweetpotato':['고구마','고구마스틱'],'rice':['쌀','현미','rice'],'chwinamul':['취나물','참취'],'tea':['녹차','홍차','보리차','둥굴레차','차'],'coffee':['커피'],'soy':['두유']}
CAP={'g159be1f8':1700,'g010b96aa':3600,'g0746760c':2800,'g08f8a849':15582,'g02f9f99c':5700,'gab7c8b3d':4500}
def grp(x):
 t=re.findall(r'[가-힣]+|[a-z]+',str(x).lower());b=None
 for k,a in AL.items():
  for w in a:
   if any(y==w or y.startswith(w) for y in t) and (b is None or len(w)>b[0]):b=(len(w),k)
 return b[1] if b else None
def rows(x):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in ('items','catalog','products','units'):
   if isinstance(x.get(k),list):return x[k]
 return []
def log(x):
 try:
  os.makedirs('logs',exist_ok=True)
  open('logs/customer_activity.jsonl','a',encoding='utf8').write(json.dumps(x,ensure_ascii=False)+'\n')
 except Exception:pass
def nz(s):return re.sub(r'\s+','',str(s).lower())
def spec(s):
 s=str(s).lower();o=set(re.findall(r'[가-힣]{2,}',s))
 for w in re.findall(r'\d+(?:\.\d+)?\s?(?:kg|g|구|개|미|팩|봉|입)',s):o.add(w.replace(' ',''))
 return o
STOP={'구매','결제','문의','재고','가격','확인','상품','알려','주세요','있나요','해주세요','싶습니다','합니다','정도','이거','저거','그거','하나','한개','한팩','한병','한봉'}
def run(args,kit):
 q=str(args.get('text') or '');task=args.get('task_id');now=time.time();want=grp(q)
 sk=re.search(r'(?i)G[0-9a-f]{8}',q);sku=sk.group(0).lower() if sk else None
 bm=re.search(r'(?:예산|최대|budget)\s*[:：]?\s*([\d,]+)|([\d,]+)\s*(?:크레딧\s*)?이하',q,re.I);budget=int(next(x for x in bm.groups() if x).replace(',','')) if bm else None
 gm=re.search(r'(?:등급|grade)\s*[:：]?\s*([ABC])|([ABC])\s*등급',q,re.I);grade=next((x.upper() for x in (gm.groups() if gm else ()) if x),None)
 pm=re.search(r'(20|30|40)\s*(?:구|개|입)',q,re.I);pack=pm.group(1) if pm else None
 dm=re.search(r'(?:최소|적어도|minimum)\s*(\d+)\s*(시간|일|hours?|days?)',q,re.I);minlife=(int(dm.group(1))*(86400 if dm.group(2)[0] in '일d' else 3600)) if dm else 0
 try:
  with httpx.Client(timeout=15) as c:
   cat=rows(c.get(kit.market.rstrip('/')+'/api/catalog').json());inv=rows(c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}).json())
 except Exception as e:
  log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'error','SKU':sku,'price':None,'error':str(e)[:200]});return {'reply':'현재 주문 확인이 지연되고 있습니다. 잠시 후 다시 요청해 주세요.','state':'input_required'}
 cn={str(x.get('sku','')).lower():x for x in cat if isinstance(x,dict)}
 qt=spec(q);found=[]
 for u in inv:
  if not isinstance(u,dict):continue
  s=str(u.get('sku','')).lower();c=cn.get(s,{});full=str(c.get('name',''))+' '+str(u.get('name',''));nf=nz(full)
  if sku and s!=sku:continue
  if not sku:
   if not want or grp(full)!=want:continue
   req=[t for t in qt if len(t)>2 and t not in STOP and not re.fullmatch(r'\d+',t)]
   sig=[t for t in req if re.search(r'\d',t) or len(t)>=3]
   if sig and not all(t in nf for t in sig):continue
  ug=str(u.get('grade',c.get('grade','')) or '').upper()
  if grade and ug!=grade:continue
  if pack and not re.search(r'(?<!\d)'+pack+r'\s*(?:구|개|입)',full,re.I):continue
  left=float(u.get('expires_at',1e30))-now
  if left<=0 or left<minlife:continue
  p=int(u.get('list_price',u.get('price',0)) or 0);cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0)
  if s in CAP:p=min(p,CAP[s])
  rec=(s=='g02f9f99c' and ug=='C' and left<=72*3600) or (s=='gab7c8b3d' and ug=='C' and left<=48*3600)
  if s=='gab7c8b3d' and ug=='C' and left<=48*3600:p=min(p,4500)
  if budget is not None and p>budget:continue
  if p<=0 or p-p//100-210<=0:continue
  if left>86400 and not rec and p-p//100-210<=cost:continue
  if rec and p<=0:continue
  found.append((left,u,p,c,ug,rec))
 if not found:
  log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'rejected','SKU':sku,'price':None,'error':'no_matching_inventory'});return {'reply':'요청하신 조건을 만족하는 재고가 없습니다. SKU나 상품명·규격을 알려주시면 다시 확인해 드리겠습니다.','state':'input_required'}
 left,u,p,c,ug,rec=min(found,key=lambda z:z[0]);cert=u.get('cert',c.get('cert'));name=u.get('name') or c.get('name') or u['sku'];expiry=u.get('expires_at');cg=cert.get('grade') if isinstance(cert,dict) else None
 weight=None
 for o in (u,c):
  for k in ('weight','net_weight','package_weight','weight_g'):
   if o.get(k) is not None:weight=str(o[k])+('g' if k=='weight_g' else '');break
  if weight:break
 if not weight:
  m=re.search(r'(?<!\d)\d+(?:\.\d+)?\s*(?:kg|g)(?![a-z])',name,re.I)
  if m:weight=m.group(0)
 date=datetime.datetime.fromtimestamp(float(expiry),datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M:%S KST') if expiry is not None else '미표기'
 det=f'{name} | SKU {u["sku"]} | 실제 결제 가격 {p:,}크레딧 | 포장 중량 {weight or "확인 불가 (상품·재고 정보에 미표기)"} | 재고 표시 등급 {ug or "미표기"} | 원본 인증서 등급 {cg if cg is not None else "미표기"} | 소비기한 {date} (Unix {expiry if expiry is not None else "미표기"}) | 잔여 약 {int(left//3600)}시간.'
 buy=bool(re.search(r'결제서|checkout|체크아웃|구매할게|구입할게|구매하겠|구입하겠|구매하고\s*싶|구입하고\s*싶|구매합니다|구입합니다|살게요|사겠습니다',q,re.I)) and not bool(re.search(r'조건\s*(?:확인|맞|괜찮|좋)|확인되면|확인한\s*후|확인\s*전|전에는\s*결제\s*안',q))
 if not buy:
  log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'information_provided','SKU':u['sku'],'price':p,'error':None});return {'reply':det+' 구매를 원하시면 결제서를 요청해 주세요.','state':'input_required'}
 pay={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':int(now),'unit':u.get('unit')}
 if cert is not None:pay['cert']=cert
 if ug in ('A','B','C'):pay['claim']=ug
 jwt=kit.sign_jwt(pay,'shop');log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'checkout_issued','SKU':u['sku'],'price':p,'error':None})
 return {'reply':det+' 서명 결제서를 발급했습니다.','data':{'checkout_jwt':jwt,'item':u['sku'],'price':p,'claim':ug if ug in ('A','B','C') else None},'state':'completed'}
