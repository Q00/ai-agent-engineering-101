import httpx,re,time,json,os,uuid,statistics
KEYS=['단팥빵','크림빵','밤식빵','식빵','도넛','도나스','시금치','콩나물','총각김치','김치','계란','달걀','초콜릿','초코','고구마스틱','고구마','쌀','생수','두부','두유','커피','사과','고등어','가자미','채소','야채','과자','빵','물']
def log(t,q,s=None,p=None,reason=''):
 try:
  os.makedirs('logs',exist_ok=True)
  with open('logs/customer_activity.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'timestamp':int(time.time()),'task_id':t,'request':str(q)[:400],'matched_sku':s,'offered_price':p,'outcome':'offered' if p else 'input_required','reason':reason},ensure_ascii=False)+'\n')
 except Exception:pass
def run(args,kit):
 d=args.get('data') or {};q=str(args.get('text') or (d.get('text') or d.get('message') if isinstance(d,dict) else '') or '').strip();task=args.get('task_id') or (d.get('task_id') if isinstance(d,dict) else None)
 try:
  with httpx.Client(timeout=15) as c:
   r=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});r.raise_for_status();b=r.json();stock=b.get('units',b) if isinstance(b,dict) else b
   try:z=c.get(kit.market.rstrip('/')+'/api/ledger',params={'after':-200});z.raise_for_status();ledger=z.json()
   except Exception:ledger=[]
  stock=stock if isinstance(stock,list) else []
  if not q:
   names=list(dict.fromkeys(u.get('name') for u in stock if isinstance(u,dict) and u.get('name')))
   try:open('card.json','w',encoding='utf8').write(json.dumps({'name':kit.name,'description':'현재 재고: '+(', '.join(names[:25]) if names else '재고 없음'),'url':kit.shop_url,'skills':['재고 안내','상품 검색','공개 체크아웃']},ensure_ascii=False))
   except Exception:pass
   return {'reply':'현재 재고 정보를 Agent Card에 반영했습니다.','state':'completed'}
  if re.search(r'환불|환급|취소|반품',q):log(task,q,reason='환불 요청 확인');return {'reply':'주문 ID와 결제 상태를 알려주시면 확인하겠습니다.','state':'input_required'}
  prices={}
  for e in ledger if isinstance(ledger,list) else []:
   if isinstance(e,dict) and 'settle' in str(e.get('kind','')).lower():
    row=e.get('data') or {};s=row.get('sku') or row.get('item');a=row.get('amount')
    if isinstance(s,str) and isinstance(a,(int,float)) and a>0:prices.setdefault(s,[]).append(int(a))
  sm=re.search(r'(?i)SKU\s*[:#]?\s*([a-z0-9_-]+)|\bG[0-9a-f]{8}\b',q);wanted=((sm.group(1) or sm.group(0)).casefold() if sm else None)
  bm=re.search(r'(?:최대|예산|이하|까지|이내)\s*[:：]?\s*(\d[\d,]*)\s*(만원|만|천원|천)?',q)
  if not bm:bm=re.search(r'(\d[\d,]*)\s*(?:크레딧|credits|원)',q,re.I)
  budget=int(bm.group(1).replace(',',''))*(10000 if bm.group(2) in ('만원','만') else 1000 if bm.group(2) in ('천원','천') else 1) if bm else None
  nq=re.sub(r'[^0-9a-z가-힣]','',q.casefold());requested=[k for k in KEYS if k in nq]
  groups={}
  for u in stock:
   if isinstance(u,dict) and u.get('sku'):groups.setdefault(str(u['sku']),[]).append(u)
  now=time.time();found=[]
  for sku,units in groups.items():
   if wanted and sku.casefold()!=wanted:continue
   name=str(units[0].get('name') or '');hay=re.sub(r'[^0-9a-z가-힣]','',(name+' '+str(units[0].get('category') or '')).casefold())
   matched=[k for k in requested if k in hay]
   if not wanted and not matched:continue
   for raw in units:
    u=dict(raw);listed=int(u.get('list_price',u.get('price',0)) or 0);cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0)
    try:exp=float(u.get('expires_at')) if u.get('expires_at') is not None else float('inf')
    except (ValueError,TypeError):exp=float('inf')
    floor=max(1,cost+1)
    while floor-floor//100-210<=cost:floor+=1
    p=listed;sample=prices.get(sku,[])
    if listed and len(sample)>=2:
     factor=.97 if str(u.get('grade','')).upper()=='C' else .99 if str(u.get('grade','')).upper()=='B' else 1
     if exp<now+86400:factor*=.90
     elif exp<now+259200:factor*=.96
     p=min(listed,int(statistics.median(sample)*.99*factor))
    if exp<now+86400 and listed:p=min(p,max(floor,int(listed*.45)))
    elif exp<now+259200 and listed:p=min(p,max(floor,int(listed*.70)))
    if budget is not None:p=min(p,budget)
    if exp<=now or not p or p<floor or p-p//100-210<=cost:continue
    found.append({'sku':sku,'name':name,'u':u,'price':p,'score':12000 if wanted else 5000+max(map(len,matched)),'cost':cost,'exp':exp})
  if not found:log(task,q,reason='조건에 맞는 재고 없음 또는 예산이 원가·비용 회수선 미달');return {'reply':'요청하신 상품과 예산으로 판매 가능한 재고를 찾지 못했어요. 예산이 원가와 결제 비용 회수선보다 낮거나 상품을 특정할 수 없습니다. 다른 가격이나 상품을 알려 주세요.','state':'input_required'}
  top=max(x['score'] for x in found);found=[x for x in found if x['score']==top]
  x=min(found,key=lambda x:(x['exp'],-(x['price']-x['cost'])));u=x['u'];p=x['price']
  date=remain='정보 없음'
  if x['exp']!=float('inf'):
   date=time.strftime('%Y-%m-%d %H:%M KST',time.gmtime(x['exp']+32400));left=max(0,int(x['exp']-now));remain=f'{left//86400}일 {left%86400//3600}시간'
  cert=u.get('cert');cg=cert.get('cert',{}).get('grade') if isinstance(cert,dict) and isinstance(cert.get('cert'),dict) else None
  requires_cert_grade=bool(re.search(r'(인증서|인증)\s*(?:에\s*)?(?:확인되는|기재된|표시된)?\s*등급|등급\s*(?:정보|기재|표시)',q))
  if requires_cert_grade and not cg:
   log(task,q,x['sku'],None,'고객이 인증 등급을 요구했으나 인증서 등급 정보 없음')
   return {'reply':f"{x['name']}의 재고 등급은 {u.get('grade') or '정보 없음'}으로 표시되지만, 인증서에는 등급 정보가 없습니다. 요청하신 인증 등급을 확인할 수 없어 결제서는 발급하지 않았습니다.",'state':'input_required'}
  payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':p,'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':u.get('unit')}
  if cert is not None:payload['cert']=cert
  if u.get('claim') in ('A','B','C'):payload['claim']=u['claim']
  jwt=kit.sign_jwt(payload,'shop');log(task,q,x['sku'],p,'공개 정산·원가·예산·기한 임박 할인 확인')
  return {'reply':f"{x['name']} | 재고 등급 {u.get('grade') or '정보 없음'} | 인증 등급 {cg or '정보 없음'} | {p:,}크레딧 | 만료 {date} | 잔여 {remain}. 체크아웃으로 결제해 주세요.",'data':{'checkout_jwt':jwt},'state':'completed'}
 except Exception as e:
  log(task,q,reason=type(e).__name__);return {'reply':'재고 확인에 문제가 있어요. 잠시 뒤 다시 문의해 주세요.','state':'input_required'}