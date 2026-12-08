import httpx,re,time,json,os,uuid,statistics
KEYS=['단팥빵','크림빵','밤식빵','식빵','도넛','시금치','콩나물','총각김치','김치','계란','달걀','초콜릿','고구마스틱','고구마','쌀','생수','두부','두유','커피','사과','고등어','가자미','채소','야채','과자','빵','물']
def log(t,q,s=None,p=None,reason=''):
 try:
  os.makedirs('logs',exist_ok=True);q=str(q)[:400];q=re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}','[이메일]',q);q=re.sub(r'(?<!\d)(?:\+?82[- .]?)?0?1[016789][- .]?\d{3,4}[- .]?\d{4}(?!\d)','[전화번호]',q);q=re.sub(r'(?<!\d)\d{10,16}(?!\d)','[민감번호]',q)
  with open('logs/customer_activity.jsonl','a',encoding='utf8') as f:f.write(json.dumps(dict(timestamp=int(time.time()),task_id=t,request=q,matched_sku=s,offered_price=p,outcome='offered' if p else 'input_required',reason=reason),ensure_ascii=False)+'\n')
 except Exception:pass
def parse_budget(q):
 patterns=[r'(?:최대|예산|이하|까지|이내)\s*[:：]?\s*(?P<amount>\d[\d,]*)\s*(?P<unit>만원|만|천원|천)?',r'(?P<amount>\d[\d,]*)\s*(?P<unit>만원|만|천원|천)?\s*(?:크레딧|credits|원)']
 for pat in patterns:
  m=re.search(pat,q,re.I)
  if m:
   amount=int(m.group('amount').replace(',',''));unit=m.group('unit') or ''
   return amount*(10000 if unit in ('만원','만') else 1000 if unit in ('천원','천') else 1)
 return None
def run(args,kit):
 d=args.get('data') or {};q=str(args.get('text') or (d.get('text') or d.get('message') if isinstance(d,dict) else '') or '').strip();task=args.get('task_id') or (d.get('task_id') if isinstance(d,dict) else None)
 try:
  with httpx.Client(timeout=15) as c:
   r=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});r.raise_for_status();v=r.json();stock=v.get('units',v) if isinstance(v,dict) else v
   try:r=c.get(kit.market.rstrip('/')+'/api/ledger',params={'after':-200});r.raise_for_status();ledger=r.json()
   except Exception:ledger=[]
  stock=stock if isinstance(stock,list) else []
  if not q:
   names=list(dict.fromkeys(u.get('name') for u in stock if isinstance(u,dict) and u.get('name')))
   try:open('card.json','w',encoding='utf8').write(json.dumps({'name':kit.name,'description':'현재 재고: '+(', '.join(names[:25]) if names else '재고 없음'),'url':kit.shop_url,'skills':['재고 안내','상품 검색','공개 체크아웃']},ensure_ascii=False))
   except Exception:pass
   return {'reply':'현재 재고 정보를 Agent Card에 반영했습니다.','state':'completed'}
  if re.search(r'환불|환급|취소|반품',q):log(task,q,reason='환불 요청 확인');return {'reply':'주문 ID와 결제 상태를 알려주시면 확인하겠습니다.','state':'input_required'}
  sm=re.search(r'(?i)SKU\s*[:#]?\s*([a-z0-9_-]+)|\bG[0-9a-f]{8}\b',q);want=(sm.group(1) or sm.group(0)).casefold() if sm else None;budget=parse_budget(q)
  nq=re.sub(r'[^0-9a-z가-힣]','',q.casefold());req=[k for k in KEYS if k in nq]
  for k in KEYS:
   if re.search(re.escape(k)+r'\s*(?:말고|제외하고|빼고)',q):req=[x for x in req if x!=k]
  if not req and not want and re.search(r'그걸로|그 상품|앞서 말한|주문할게|구매할게',q):
   h=args.get('history') or (d.get('history') if isinstance(d,dict) else []) or [];txt=' '.join(str(m.get('text') or m.get('content') or '') for m in h if isinstance(m,dict));req=[k for k in KEYS if k in re.sub(r'[^0-9a-z가-힣]','',txt.casefold())]
  prices={}
  for e in ledger if isinstance(ledger,list) else []:
   if isinstance(e,dict) and 'settle' in str(e.get('kind','')).lower():
    row=e.get('data') or {};s=row.get('sku') or row.get('item');a=row.get('amount')
    if isinstance(s,str) and isinstance(a,(int,float)) and a>0:prices.setdefault(s,[]).append(int(a))
  groups={}
  for u in stock:
   if isinstance(u,dict) and u.get('sku'):groups.setdefault(str(u['sku']),[]).append(u)
  now=time.time();found=[]
  for sku,units in groups.items():
   if want and sku.casefold()!=want:continue
   u0=units[0];name=str(u0.get('name') or '');hay=re.sub(r'[^0-9a-z가-힣]','',(name+' '+str(u0.get('category') or '')).casefold());matches=[k for k in req if k in hay]
   if not want and not matches:continue
   for raw in units:
    u=dict(raw);listed=int(u.get('list_price',u.get('price',0)) or 0);cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0)
    try:exp=float(u['expires_at']) if u.get('expires_at') is not None else float('inf')
    except (ValueError,TypeError):exp=float('inf')
    floor=max(1,cost+1)
    while floor-floor//100-210<=cost:floor+=1
    p=listed;sample=prices.get(sku,[])
    if listed and len(sample)>=2:
     factor=.97 if str(u.get('grade','')).upper()=='C' else .99 if str(u.get('grade','')).upper()=='B' else 1;factor*=.90 if exp<now+86400 else .96 if exp<now+259200 else 1;p=min(listed,int(statistics.median(sample)*.99*factor))
    if exp<now+86400 and listed:p=min(p,max(floor,int(listed*.45)))
    elif exp<now+259200 and listed:p=min(p,max(floor,int(listed*.70)))
    if budget is not None:p=min(p,budget)
    if exp<=now or not p or p<floor or p-p//100-210<=cost:continue
    found.append(dict(sku=sku,name=name,u=u,price=p,score=12000 if want else 5000+max(map(len,matches)),exp=exp,cost=cost))
  if not found:log(task,q,reason='조건에 맞는 재고 없음 또는 예산 미달');return {'reply':'요청하신 상품과 예산으로 판매 가능한 재고를 찾지 못했습니다. 다른 가격이나 상품을 알려 주세요.','state':'input_required'}
  score=max(x['score'] for x in found);x=min((a for a in found if a['score']==score),key=lambda a:(a['exp'],-(a['price']-a['cost'])));u=x['u'];cert=u.get('cert');cg=cert.get('cert',{}).get('grade') if isinstance(cert,dict) and isinstance(cert.get('cert'),dict) else None
  if re.search(r'(인증서|인증)\s*(?:에\s*)?(?:확인되는|기재된|표시된)?\s*등급|등급\s*(?:정보|기재|표시)',q) and not cg:
   log(task,q,x['sku'],reason='인증 등급 확인 불가');return {'reply':'인증서에 등급 정보가 없어 요청하신 인증 등급을 확인할 수 없습니다. 결제서를 발급하지 않았습니다.','state':'input_required'}
  left=max(0,int(x['exp']-now));date=time.strftime('%Y-%m-%d %H:%M KST',time.gmtime(x['exp']+32400)) if x['exp']!=float('inf') else '정보 없음';remain=f'{left//86400}일 {left%86400//3600}시간' if x['exp']!=float('inf') else '정보 없음'
  payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':x['price'],'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':u.get('unit')}
  if cert is not None:payload['cert']=cert
  if u.get('claim') in ('A','B','C'):payload['claim']=u['claim']
  jwt=kit.sign_jwt(payload,'shop');log(task,q,x['sku'],x['price'],'가격·원가·기한 확인')
  return {'reply':f"{x['name']} | 재고 등급 {u.get('grade') or '정보 없음'} | 인증 등급 {cg or '정보 없음'} | {x['price']:,}크레딧 | 만료 {date} | 잔여 {remain}. 체크아웃으로 결제해 주세요.",'data':{'checkout_jwt':jwt},'state':'completed'}
 except Exception as e:log(task,q,reason=type(e).__name__);return {'reply':'재고 확인에 문제가 있어요. 잠시 뒤 다시 문의해 주세요.','state':'input_required'}