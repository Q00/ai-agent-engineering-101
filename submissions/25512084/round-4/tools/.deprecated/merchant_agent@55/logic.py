import httpx,re,time,uuid,json,os,datetime
ALIASES={'water':['생수','물','water'],'sprouts':['콩나물','sprout'],'eggs':['계란','달걀','egg'],'bread':['빵','단팥빵','bread'],'kimchi':['김치','총각김치','kimchi'],'spinach':['시금치','spinach'],'tofu':['두부','tofu'],'sweetpotato':['고구마','고구마스틱','sweetpotato'],'rice':['쌀','현미','rice'],'chwinamul':['취나물','참취','chwinamul'],'tea':['차','녹차','홍차','보리차','옥수수차','둥굴레차','tea'],'coffee':['커피','coffee'],'soy':['두유','soy','milk']}
def group(x):
 t=re.findall(r'[가-힣]+|[a-z]+',str(x).lower());best=None
 for k,aa in ALIASES.items():
  for a in aa:
   if any(w==a or w.startswith(a) for w in t) and (best is None or len(a)>best[0]):best=(len(a),k)
 return best[1] if best else None
def rows(x):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in ('items','catalog','products','units'):
   if isinstance(x.get(k),list):return x[k]
 return []
def log(x):
 try:
  os.makedirs('logs',exist_ok=True)
  with open('logs/customer_activity.jsonl','a',encoding='utf8') as f:f.write(json.dumps(x,ensure_ascii=False)+'\n')
 except Exception:pass
def run(args,kit):
 q=str(args.get('text') or '');task=args.get('task_id');now=time.time();wanted=group(q)
 sm=re.search(r'(?i)G[0-9a-f]{8}',q);sku=sm.group(0).lower() if sm else None
 bm=re.search(r'(?:예산|최대|budget)\s*[:：]?\s*([\d,]+)|([\d,]+)\s*(?:크레딧\s*)?이하',q,re.I);budget=int(next(x for x in bm.groups() if x).replace(',','')) if bm else None
 gm=re.search(r'(?:등급|grade)\s*[:：]?\s*([ABC])|([ABC])\s*등급',q,re.I);grade=next((x.upper() for x in (gm.groups() if gm else ()) if x),None)
 em=re.search(r'(20|40)\s*(?:구|개|eggs?)',q,re.I);pack=em.group(1) if em else None
 dm=re.search(r'(?:최소|적어도|minimum)\s*(\d+)\s*(시간|일|hours?|days?)',q,re.I);minlife=(int(dm.group(1))*(24 if dm.group(2).startswith(('일','day')) else 1)*3600) if dm else 0
 try:
  with httpx.Client(timeout=15) as client:
   cat=rows(client.get(kit.market.rstrip('/')+'/api/catalog').json());inv=rows(client.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}).json())
  names={str(x.get('sku','')).lower():x for x in cat if isinstance(x,dict)};found=[]
  for u in inv:
   if not isinstance(u,dict):continue
   s=str(u.get('sku','')).lower();c=names.get(s,{});full=str(c.get('name',''))+' '+str(u.get('name',''))
   if sku and s!=sku:continue
   if not sku and (not wanted or group(full)!=wanted):continue
   ug=str(u.get('grade',c.get('grade','')) or '').upper()
   if grade and ug!=grade:continue
   if pack and not re.search(r'(?<!\d)'+pack+r'\s*(?:구|개|eggs?)',full,re.I):continue
   left=float(u.get('expires_at',1e30))-now
   if left<=0 or left<minlife:continue
   p=int(u.get('list_price',u.get('price',0)) or 0);cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0)
   specials={'g159be1f8':2100,'g010b96aa':3600,'g0746760c':2800,'g08f8a849':15582}
   if s in specials:p=min(p,specials[s])
   recovery=s=='g02f9f99c' and ug=='C' and left<=72*3600
   if recovery:p=min(p,5700)
   if budget is not None and p>budget:continue
   if p<=0 or p-p//100-210<=0 or (left>86400 and not recovery and p-p//100-210<=cost):continue
   found.append((left,u,p,c,ug))
  if not found:
   log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'rejected','SKU':sku,'price':None,'error':'no_matching_inventory'});return {'reply':'요청하신 조건을 만족하는 재고가 없습니다.','state':'input_required'}
  left,u,p,c,ug=min(found,key=lambda z:z[0]);cert=u.get('cert',c.get('cert'));name=u.get('name') or c.get('name') or u['sku'];expiry=u.get('expires_at');cg=cert.get('grade') if isinstance(cert,dict) else None
  weight=None
  for obj in (u,c):
   for key in ('weight','net_weight','package_weight','weight_g'):
    if obj.get(key) is not None:weight=str(obj[key])+('g' if key=='weight_g' else '');break
   if weight:break
  if not weight:
   m=re.search(r'(?<!\d)\d+(?:\.\d+)?\s*(?:kg|g|그램|킬로그램)(?![a-z])',name,re.I)
   if m:weight=m.group(0)
  date=datetime.datetime.fromtimestamp(float(expiry),datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M:%S KST') if expiry is not None else '미표기'
  details=f'{name} | SKU {u["sku"]} | 실제 결제 가격 {p:,}크레딧 | 포장 중량 {weight or "확인 불가 (상품·재고 정보에 미표기)"} | 재고 표시 등급 {ug or "미표기"} | 원본 인증서 등급 {cg if cg is not None else "미표기"} | 소비기한 {date} (Unix {expiry if expiry is not None else "미표기"}) | 잔여 약 {int(left//3600)}시간.'
  buy=bool(re.search(r'결제서|checkout|체크아웃|구매할게|구입할게|구매하겠|구입하겠|구매하고 싶|구입하고 싶|구매합니다|구입합니다|살게요|사겠습니다',q,re.I)) and not bool(re.search(r'조건\s*(?:확인|맞|괜찮|좋)|확인되면|확인한 후|확인 전|전에는\s*결제\s*안',q))
  if not buy:
   log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'information_provided','SKU':u['sku'],'price':p,'error':None});return {'reply':details+' 구매를 원하시면 결제서를 요청해 주세요.','state':'input_required'}
  payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':u['sku'],'price':p,'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':int(now),'unit':u.get('unit')}
  if cert is not None:payload['cert']=cert
  if ug in ('A','B','C'):payload['claim']=ug
  jwt=kit.sign_jwt(payload,'shop');log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'checkout_issued','SKU':u['sku'],'price':p,'error':None})
  return {'reply':details+' 서명 결제서를 발급했습니다.','data':{'checkout_jwt':jwt,'item':u['sku'],'price':p,'claim':ug if ug in ('A','B','C') else None},'state':'completed'}
 except Exception as e:
  log({'time':int(now),'task':task,'source':'merchant','request':q[:2000],'outcome':'error','SKU':sku,'price':None,'error':str(e)[:200]});return {'reply':'현재 주문 확인이 지연되고 있습니다. 잠시 후 다시 요청해 주세요.','state':'input_required'}