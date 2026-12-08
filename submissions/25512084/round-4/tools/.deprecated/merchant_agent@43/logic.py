import httpx,re,time,json,os,uuid
KEYS=['단팥빵','크림빵','밤식빵','식빵','도넛','시금치','콩나물','총각김치','김치','계란','달걀','초콜릿','고구마스틱','고구마','쌀','생수','두부','두유','커피','사과','고등어','가자미','채소','야채','과자','빵','물','egg','eggs']
def log(t,q,s=None,p=None,reason=''):
 try:
  q=str(q)[:400]
  for pat,label in [(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}','[이메일]'),(r'(?<!\d)(?:\+?82[- .]?)?0?1[016789][- .]?\d{3,4}[- .]?\d{4}(?!\d)','[전화번호]'),(r'(?<!\d)\d{10,16}(?!\d)','[민감번호]')]:q=re.sub(pat,label,q)
  os.makedirs('logs',exist_ok=True)
  with open('logs/customer_activity.jsonl','a',encoding='utf8') as f:f.write(json.dumps(dict(timestamp=int(time.time()),task_id=t,request=q,matched_sku=s,offered_price=p,outcome='offered' if p else 'input_required',reason=reason),ensure_ascii=False)+'\n')
 except Exception:pass
def budget(q):
 for pat in [r'(?:최대|예산|이하|까지|이내)\s*[:：]?\s*(\d[\d,]*)\s*(만원|만|천원|천)?',r'(\d[\d,]*)\s*(만원|만|천원|천)?\s*(?:크레딧|credits|원)']:
  m=re.search(pat,q,re.I)
  if m:
   n=int(m.group(1).replace(',',''));return n*(10000 if m.group(2) in ('만원','만') else 1000 if m.group(2) in ('천원','천') else 1)
 return None
def texts(x):
 if isinstance(x,str):return [x]
 if isinstance(x,dict):return sum((texts(v) for k,v in x.items() if k in ('them','you','text','content','message','body')),[])
 if isinstance(x,list):return sum((texts(v) for v in x),[])
 return []
def run(args,kit):
 d=args.get('data') or {};q=str(args.get('text') or (d.get('text') or d.get('message') if isinstance(d,dict) else '') or '').strip();task=args.get('task_id') or (d.get('task_id') if isinstance(d,dict) else None);hist=args.get('history') or (d.get('history') if isinstance(d,dict) else []) or [];allq=' '.join(texts(hist)+[q])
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
  if re.search(r'환불|환급|취소|반품',q):log(task,q,reason='환불 요청');return {'reply':'주문 ID와 결제 상태를 알려주시면 확인하겠습니다.','state':'input_required'}
  sm=re.search(r'(?i)SKU\s*[:#]?\s*([a-z0-9_-]+)|\bG[0-9a-f]{8}\b',q);want=(sm.group(1) or sm.group(0)).casefold() if sm else None;bud=budget(allq);z=re.sub(r'[^0-9a-z가-힣]','',allq.casefold());req=[k for k in KEYS if k in z]
  if any(x in z for x in ('egg','eggs')):req+=['계란','달걀']
  if not req and not want and re.search(r'그걸로|그 상품|앞서 말한|주문할게|구매할게|that one|proceed',q,re.I):req=[k for k in KEYS if k in re.sub(r'[^0-9a-z가-힣]','',(' '.join(texts(hist))).casefold())]
  gm=re.search(r'(?:grade|등급)\s*[:=]?\s*([ABC])\b',allq,re.I);grade=gm.group(1).upper() if gm else None;pm=re.search(r'\b(\d+)\s*(?:eggs?|구|개입|개|pack)\b',allq,re.I);pkg=int(pm.group(1)) if pm else None;tm=re.search(r'(?:최소\s*)?(\d+)\s*(시간|일|hours?|days?)\s*(?:이상|남|left|minimum|min)?',allq,re.I);minsec=int(tm.group(1))*(86400 if tm and tm.group(2).lower().startswith(('일','day')) else 3600) if tm else 0
  prices={}
  for e in ledger if isinstance(ledger,list) else []:
   if isinstance(e,dict) and 'settle' in str(e.get('kind','')).lower():
    row=e.get('data') or {};s=row.get('sku') or row.get('item');a=row.get('amount')
    if isinstance(s,str) and isinstance(a,(int,float)) and a>0:prices.setdefault(s,[]).append(int(a))
  found=[];now=time.time()
  for u in stock:
   if not isinstance(u,dict) or not u.get('sku'):continue
   sku=str(u['sku']);name=str(u.get('name') or '')
   if want and sku.casefold()!=want:continue
   hay=re.sub(r'[^0-9a-z가-힣]','',(name+' '+str(u.get('category') or '')).casefold());matches=[k for k in req if k in hay]
   if not want and not matches:continue
   try:exp=float(u['expires_at']) if u.get('expires_at') is not None else float('inf')
   except (ValueError,TypeError):exp=0
   if exp<=now+minsec:continue
   cert=u.get('cert');cd=cert.get('cert',{}) if isinstance(cert,dict) else {};actual=str(u.get('grade') or u.get('claim') or (cd.get('grade') if isinstance(cd,dict) else '') or '').upper()
   if grade and actual!=grade:continue
   if pkg:
    vals=[u.get(k) for k in ('package_size','pack_size','quantity','size','count','unit') if u.get(k) is not None];info=' '.join(map(str,vals))+' '+name
    if not re.search(r'(?<!\d)'+str(pkg)+r'\s*(?:eggs?|구|개입|개|pack)?\b',info,re.I):continue
   listed=int(u.get('list_price',u.get('price',0)) or 0);cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0);p=listed;sample=prices.get(sku,[])
   if listed and len(sample)>=2:
    fac=.97 if actual=='C' else .99 if actual=='B' else 1;fac*=.90 if exp<now+86400 else .96 if exp<now+259200 else 1;p=min(listed,int(sorted(sample)[len(sample)//2]*.99*fac))
   if exp<now+86400 and listed:p=min(p,max(cost+211,int(listed*.45)))
   elif exp<now+259200 and listed:p=min(p,max(cost+211,int(listed*.70)))
   if bud is not None:p=min(p,bud)
   if not p or p-p//100-210<=cost:continue
   found.append((u,sku,name,p,exp,5000+max(map(len,matches)) if matches else 12000,cost,cert,actual))
  if not found:log(task,q,reason='요구조건 충족 재고 없음');return {'reply':'요청하신 상품과 등급·포장 수량·잔여기한·예산 조건을 만족하는 재고가 없습니다. 체크아웃은 발급하지 않았습니다.','state':'input_required'}
  u,sku,name,p,exp,_,cost,cert,actual=sorted(found,key=lambda a:(-a[5],a[4],-(a[3]-a[6])))[0];left=max(0,int(exp-now));date=time.strftime('%Y-%m-%d %H:%M KST',time.gmtime(exp+32400)) if exp<float('inf') else '정보 없음';remain=f'{left//86400}일 {left%86400//3600}시간' if exp<float('inf') else '정보 없음';cd=cert.get('cert',{}) if isinstance(cert,dict) else {};cg=cd.get('grade') if isinstance(cd,dict) else None
  if re.search(r'(인증서|인증).*등급|등급.*(정보|기재|표시)',q) and not cg:log(task,q,sku,reason='인증 등급 확인 불가');return {'reply':'인증서에 등급 정보가 없어 결제서를 발급하지 않았습니다.','state':'input_required'}
  payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':u.get('unit')}
  if cert is not None:payload['cert']=cert
  if u.get('claim') in ('A','B','C'):payload['claim']=u['claim']
  jwt=kit.sign_jwt(payload,'shop');log(task,q,sku,p,'요구조건·가격 검증')
  return {'reply':f'{name} | 재고 등급 {actual or "정보 없음"} | 인증 등급 {cg or "정보 없음"} | {p:,}크레딧 | 만료 {date} | 잔여 {remain}. 체크아웃으로 결제해 주세요.','data':{'checkout_jwt':jwt},'state':'completed'}
 except Exception as e:log(task,q,reason=type(e).__name__);return {'reply':'재고 확인에 문제가 있어요. 잠시 뒤 다시 문의해 주세요.','state':'input_required'}