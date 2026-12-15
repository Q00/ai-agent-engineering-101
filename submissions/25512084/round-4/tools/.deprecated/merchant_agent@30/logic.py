import httpx,json,re,time,os,uuid
N=lambda s:re.sub(r'[^0-9a-z가-힣]','',str(s or '').casefold())
A={'야채':'채소','달걀':'계란','삼겹살':'돼지고기','돈육':'돼지고기','한우':'소고기','생선':'수산','해산물':'수산','과자':'간식','베이커리':'빵','생필품':'생활용품','세제':'생활용품','밀키트':'즉석식품','생수':'생수','물':'생수','우유':'유제품','라면':'면류','과일류':'과일'}
def ts(s):return [N(x) for x in re.findall(r'[0-9a-z]+|[가-힣]+',str(s or '').casefold()) if N(x)]
def txt(x):
 if isinstance(x,str):return x
 if isinstance(x,list):return ' '.join(map(txt,x))
 if isinstance(x,dict):return ' '.join(txt(x.get(k,'')) for k in ('them','you','data','text','content','message','history','messages'))
 return ''
def log(*a,**kw):
 try:
  t,q,s,p,o,r=(list(a)+[None]*6)[:6];q=str(q or '')[:500]
  for pat in (r'(?i)(bearer\s+)[^\s,;]+',r'eyJ[\w-]+\.[\w-]+\.[\w-]+',r'0x[a-f\d]{40,}',r'(?i)(jwt|token|access_token|refresh_token|api[_-]?key|authorization|signature|secret|private[_-]?key|password)\s*[=:：]\s*[^\s,;]+'):q=re.sub(pat,'[redacted]',q)
  os.makedirs('logs',exist_ok=True)
  with open('logs/customer_activity.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'timestamp':int(time.time()),'task_id':t,'request':q,'matched_sku':s,'offered_price':p,'outcome':o or 'input_required','reason':r or kw.get('reason','')},ensure_ascii=False)+'\n')
 except Exception:pass
def run(args,kit):
 d=args.get('data') or {};q=str(args.get('text') or (d.get('text') or d.get('message') if isinstance(d,dict) else '') or '').strip();task=args.get('task_id') or (d.get('task_id') if isinstance(d,dict) else None);hist=txt(args.get('history') or args.get('context') or [])
 try:
  with httpx.Client(timeout=12) as c:r=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});r.raise_for_status();b=r.json()
  stock=b.get('units',b) if isinstance(b,dict) else b;stock=stock if isinstance(stock,list) else [];now=time.time()
  if not q:
   names=list(dict.fromkeys(u.get('name') for u in stock if isinstance(u,dict) and u.get('name')))
   try:open('card.json','w',encoding='utf8').write(json.dumps({'name':kit.name,'description':'현재 재고: '+(', '.join(names[:30]) if names else '재고 없음'),'url':kit.shop_url,'skills':['재고 안내','한국어 상품명·동의어 검색','범주별 상품 검색','조건별 추천','공개 체크아웃','환불 문의 안내']},ensure_ascii=False))
   except Exception:pass
   return {'reply':'현재 재고 정보를 Agent Card에 반영했습니다.','state':'completed'}
  if re.search(r'환불|환급|취소|반품',q):log(task,q,reason='환불 요청 확인 필요');return {'reply':'주문 ID와 결제 상태를 알려주시면 확인하겠습니다. 확인 전에는 환불을 약속하거나 중복 처리하지 않겠습니다.','state':'input_required'}
  sm=re.search(r'(?i)SKU\s*[:#]?\s*([a-z0-9_-]+)|\bG[0-9a-f]{8}\b',q);wanted=((sm.group(1) or sm.group(0)).casefold() if sm else None);qt=ts(q);words=[w for w in qt if len(w)>1 and w not in {N(k) for k in A}]
  if not words and hist:words=[w for w in ts(hist) if len(w)>1 and w not in {N(k) for k in A}]
  bm=re.search(r'(?:최대|예산|이하|까지|이내|한도)\s*[:：]?\s*(\d[\d,]*)\s*(만원|만|천원|천)?',q);budget=int(bm.group(1).replace(',',''))*(10000 if bm.group(2) in ('만원','만') else 1000 if bm.group(2) in ('천원','천') else 1) if bm else None
  gm=re.search(r'(?:등급|품질)\s*([ABC])\s*급?|([ABC])\s*등급',q,re.I);grade=(gm[1] or gm[2]).upper() if gm else None;hm=re.search(r'(?:최소|적어도|이상)\s*(\d+)\s*시간',q);hours=int(hm[1]) if hm else None
  sizes=[N(a+b) for a,b in re.findall(r'(\d+(?:[.,]\d+)?)\s*(kg|g|mg|ml|l|리터|그램|킬로|구|매|개입|입|미)',q,re.I)];groups={}
  for u in stock:
   if isinstance(u,dict) and u.get('sku'):groups.setdefault(str(u['sku']),[]).append(u)
  found=[];bad=[]
  for sku,units in groups.items():
   if wanted and sku.casefold()!=wanted:continue
   f=units[0];name=str(f.get('name') or '');cat=str(f.get('category') or '');nt=ts(name);ct=ts(cat);zn=N(name);score=12000 if wanted else 10000+len(zn) if zn and zn in N(q) else 0
   for w in words:
    if w in nt:score=max(score,8000+len(w)*10)
    elif len(w)>=3 and any(w in t for t in nt):score=max(score,5000+len(w)*10)
    if w in ct:score=max(score,2500+len(w)*5)
   # Alias keys and canonical terms are whole-token matches, not substrings.
   for k,v in A.items():
    if N(k) in qt and (N(v) in nt or N(v) in ct):score=max(score,2000+len(N(v))*5)
   if not score:continue
   opts=[]
   for raw in units:
    u=dict(raw);p=int(u.get('list_price',u.get('price',0)) or 0);cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0)
    try:e=float(u['expires_at']) if u.get('expires_at') is not None else None
    except (TypeError,ValueError):e=None
    why='만료' if e is not None and e<=now else '예산 초과' if budget is not None and p>budget else '등급 불일치' if grade and str(u.get('grade','')).upper()!=grade else '유통기한 조건 미달' if hours and (e is None or e-now<hours*3600) else '포장 규격 불일치' if sizes and not any(s in N(str(u.get('package_size',''))+' '+name+' '+str(u.get('unit',''))) for s in sizes) else '수익성 미달' if p<=0 or p-p//100-210-cost<=0 else None
    if why:bad.append(why);continue
    u['_count']=len(units);opts.append({'unit':u,'sku':sku,'name':name,'price':p,'profit':p-p//100-210-cost,'score':score})
   if opts:found.append(max(opts,key=lambda x:x['profit']))
  if not found:
   log(task,q,reason=bad[0] if bad else '조건에 맞는 재고 없음');return {'reply':'요청 조건에 맞는 판매 가능 상품을 찾지 못했어요. 조건을 바꿔 문의해 주세요.','state':'input_required'}
  top=max(x['score'] for x in found);found=[x for x in found if x['score']==top]
  if len(found)>1:
   cs=sorted(found,key=lambda x:(-x['score'],x['price']))[:5];log(task,q,reason='복수 후보 확인 필요');return {'reply':'조건에 맞는 상품이 여러 가지예요: '+' / '.join(x['name'] for x in cs)+' 중 어떤 상품을 원하시나요?','data':{'choices':[{'sku':x['sku'],'name':x['name'],'price':x['price']} for x in cs]},'state':'input_required'}
  x=found[0];u=x['unit'];date=remain='정보 없음'
  try:e=float(u['expires_at']);date=time.strftime('%Y-%m-%d %H:%M KST',time.gmtime(e+32400));left=max(0,int(e-now));remain=f'{left//86400}일 {left%86400//3600}시간'
  except (KeyError,TypeError,ValueError):pass
  cert=u.get('cert');cg=cert.get('cert',{}).get('grade') if isinstance(cert,dict) and isinstance(cert.get('cert'),dict) else None;p={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':x['price'],'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':u.get('unit')}
  if cert is not None:p['cert']=cert
  if u.get('claim') in ('A','B','C'):p['claim']=u['claim']
  jwt=kit.sign_jwt(p,'shop');log(task,q,x['sku'],x['price'],'offered','재고·조건·수익성 확인')
  return {'reply':f"{x['name']} | 포장 {u.get('package_size') or u.get('unit') or '정보 없음'} | 재고 {u['_count']}개 | 재고 등급 {u.get('grade') or '정보 없음'} | 인증 등급 {cg or '정보 없음'} | {x['price']:,}크레딧 | 만료 {date} | 잔여 {remain}. 체크아웃으로 결제해 주세요.",'data':{'checkout_jwt':jwt,'sku':x['sku'],'item':x['sku'],'name':x['name'],'price':x['price'],'unit':u.get('unit'),'currency':'credits'},'state':'completed'}
 except Exception as e:
  log(task,q,reason=type(e).__name__);return {'reply':'재고 확인에 문제가 있어요. 잠시 뒤 다시 문의해 주세요.','state':'input_required'}