import httpx,json,re,time,os,uuid
N=lambda s:re.sub(r'[^0-9a-z가-힣]','',str(s or '').casefold())
A={'야채':'채소','달걀':'계란','삼겹살':'돼지고기','돈육':'돼지고기','한우':'소고기','생선':'수산','해산물':'수산','과자':'간식','베이커리':'빵','생필품':'생활용품','세제':'생활용품','밀키트':'즉석식품','생수':'물','우유':'유제품','라면':'면류','과일류':'과일'}
def ht(x):
 if isinstance(x,str):return x
 if isinstance(x,list):return ' '.join(map(ht,x))
 if isinstance(x,dict):return ' '.join(ht(x.get(k,'')) for k in ('them','you','data','text','content','message','history','messages'))
 return ''
def log(t,q,s=None,p=None,o='input_required',reason=''):
 try:
  q=str(q or '')[:500]
  for pat,rep in [(r'(?i)(bearer\s+)[^\s,;]+',r'\1[redacted]'),(r'eyJ[\w-]+\.[\w-]+\.[\w-]+','[redacted JWT]'),(r'0x[a-f\d]{40,}','[redacted]'),(r'(?i)(jwt|token|access_token|refresh_token|api[_-]?key|authorization|signature|secret|private[_-]?key|password)\s*[=:：]\s*[^\s,;]+',r'\1=[redacted]')]:q=re.sub(pat,rep,q)
  os.makedirs('logs',exist_ok=True)
  with open('logs/customer_activity.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'timestamp':int(time.time()),'task_id':t,'request':q,'matched_sku':s,'offered_price':p,'outcome':o,'reason':reason},ensure_ascii=False)+'\n')
 except Exception:pass
def run(args,kit):
 d=args.get('data') or {};q=str(args.get('text') or (d.get('text') or d.get('message') if isinstance(d,dict) else '') or '').strip();h=args.get('history') or args.get('context') or [];hist=ht(h);task=args.get('task_id') or (d.get('task_id') if isinstance(d,dict) else None)
 try:
  with httpx.Client(timeout=12) as c:r=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});r.raise_for_status();b=r.json()
  stock=b.get('units',b) if isinstance(b,dict) else b;stock=stock if isinstance(stock,list) else [];now=time.time()
  if not q:
   names=list(dict.fromkeys(u.get('name') for u in stock if isinstance(u,dict) and u.get('name')))
   try:open('card.json','w',encoding='utf8').write(json.dumps({'name':kit.name,'description':'현재 재고: '+(', '.join(names[:30]) if names else '재고 없음'),'url':kit.shop_url,'skills':[]},ensure_ascii=False))
   except Exception:pass
   return {'reply':'현재 재고 정보를 Agent Card에 반영했습니다.','state':'completed'}
  if re.search(r'환불|환급|취소|반품',q):log(task,q,reason='환불 요청: 주문 확인 필요');return {'reply':'주문 ID와 결제 상태를 알려주시면 확인하겠습니다. 확인 전에는 환불을 약속하거나 중복 처리하지 않겠습니다.','state':'input_required'}
  z=N(q);follow=bool(re.search(r'그거|그걸로|그 상품|아까|앞서|이걸로',q));tokens=[N(w) for w in re.findall(r'[0-9a-z]+|[가-힣]+',q) if len(N(w))>1];tokens += [N(v) for k,v in A.items() if N(k) in z]
  mx=[]
  for m in re.finditer(r'(?:최대|예산|이하|까지|이내|한도)\s*[:：]?\s*(\d[\d,]*)\s*(만원|만|천원|천)?|(\d[\d,]*)\s*(만원|만|천원|천)?\s*(?:원\s*)?(?:이하|까지|이내|미만)',q):
   n=int((m.group(1) or m.group(3)).replace(',',''));u=m.group(2) or m.group(4);mx.append(n*(10000 if u in ('만원','만') else 1000 if u in ('천원','천') else 1))
  gm=re.search(r'(?:등급|품질)\s*([ABC])\s*급?|([ABC])\s*등급',q,re.I);grade=(gm[1] or gm[2]).upper() if gm else None;hm=re.search(r'(?:최소|적어도|이상)\s*(\d+)\s*시간',q);hours=int(hm[1]) if hm else None
  qm=re.search(r'(\d+)\s*(개|팩|봉|병|세트|통|박스|장|마리)\s*(?:주문|구매|필요|주세요)?',q);qty=int(qm[1]) if qm and re.search(r'주문|구매|수량|필요|주세요',q) else 1
  sizes=[N(a+b) for a,b in re.findall(r'(\d+(?:[.,]\d+)?)\s*(kg|g|mg|ml|l|리터|그램|킬로|구|매|개입|입|미)',q,re.I)]
  excluded=[]
  for m in re.finditer(r'말고|제외(?:하고)?|빼고|없이|싫어|안\s*먹|먹지\s*않|원하지\s*않',q):
   left=q[:m.start()];right=q[m.end():];side=left if m[0] in ('말고','제외','제외하고','빼고') else right;excluded.append(N(side[-30:] if side is left else re.split(r'[,，.!?;또는그리고]',side,1)[0][:30]))
  delegated=any(x in q for x in ('아무거나','골라줘','알아서','맡길게','추천','가장 저렴','가성비'));cheap=any(x in q for x in ('저렴','싼 걸','가격 낮','가성비'))
  groups={}
  for u in stock:
   if isinstance(u,dict) and u.get('sku'):groups.setdefault(str(u['sku']),[]).append(u)
  found=[];bad=[]
  for sku,units in groups.items():
   first=units[0];name=str(first.get('name') or '');cat=str(first.get('category') or '');target=N(name+' '+cat+' '+str(first.get('package_size') or ''));score=5000 if (sku.casefold() in q.casefold() or (name and N(name) in z)) else 4500 if follow and name and N(name) in N(hist) else 0
   for w in tokens:
    if w in N(name):score=max(score,1400+len(w)*8)
    elif w in N(cat):score=max(score,500+len(w)*4)
   for k,v in A.items():
    if N(k) in z and N(v) in target:score=max(score,1300+len(N(k))*8)
   if not score:continue
   if any(x and x in target for x in excluded):bad.append('제외 조건');continue
   opts=[]
   for raw in units:
    u=dict(raw);price=int(u.get('list_price',u.get('price',0)) or 0);cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0)
    try:e=float(u['expires_at']) if u.get('expires_at') is not None else None
    except (TypeError,ValueError):e=None
    why='만료' if e is not None and e<=now else '예산 초과' if mx and price>min(mx) else '등급 불일치' if grade and str(u.get('grade','')).upper()!=grade else '유통기한 조건 미달' if hours and (e is None or e-now<hours*3600) else '포장 규격 불일치' if sizes and not any(s in N(str(u.get('package_size',''))+' '+str(u.get('name',''))+' '+str(u.get('unit',''))) for s in sizes) else '수량 부족' if qty>len(units) else '수익성 미달' if price<=0 or price-price//100-210-cost<=0 else None
    if why:bad.append(why);continue
    u['_count']=len(units);opts.append({'unit':u,'sku':sku,'name':str(u.get('name') or name),'price':price,'profit':price-price//100-210-cost,'score':score})
   if opts:found.append(max(opts,key=lambda x:((-x['price'] if cheap else x['profit']),x['score'])))
  if qty>1:log(task,q,reason='요청 수량 확인 필요');return {'reply':f'{qty}개 요청을 확인했어요. 수량을 확인한 뒤 안내하겠습니다.','data':{'requested_quantity':qty},'state':'input_required'}
  if not found:
   why=bad[0] if bad else '조건에 맞는 재고 없음';log(task,q,reason=why);return {'reply':'요청 조건에 맞는 판매 가능 상품을 찾지 못했어요. 조건을 바꿔 문의해 주세요.','data':{'available':bool(stock),'reason':why},'state':'input_required'}
  found.sort(key=lambda x:(-x['score'],-x['profit']))
  if len(found)>1 and found[1]['score']>=found[0]['score']-25 and not delegated:
   cs=found[:4];log(task,q,reason='복수 후보');return {'reply':'조건에 맞는 상품이 여러 가지예요: '+' / '.join(x['name'] for x in cs)+' 중 어떤 상품을 원하시나요?','data':{'choices':[{'sku':x['sku'],'name':x['name'],'price':x['price']} for x in cs]},'state':'input_required'}
  x=found[0];u=x['unit'];date=remain='정보 없음'
  try:e=float(u['expires_at']);date=time.strftime('%Y-%m-%d %H:%M KST',time.gmtime(e+32400));left=max(0,int(e-now));remain=f'{left//86400}일 {left%86400//3600}시간'
  except (KeyError,TypeError,ValueError):pass
  cert=u.get('cert');cg=cert.get('cert',{}).get('grade') if isinstance(cert,dict) and isinstance(cert.get('cert'),dict) else None;p={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':x['price'],'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':u.get('unit')}
  if cert is not None:p['cert']=cert
  if u.get('claim') in ('A','B','C'):p['claim']=u['claim']
  jwt=kit.sign_jwt(p,'shop');log(task,q,x['sku'],x['price'],'offered','재고·조건·수익성 확인');return {'reply':f"{x['name']} | 포장 {u.get('package_size') or u.get('unit') or '정보 없음'} | 재고 {u['_count']}개 | 재고 등급 {u.get('grade') or '정보 없음'} | 인증 등급 {cg or '정보 없음'} | {x['price']:,}크레딧 | 만료 {date} | 잔여 {remain}. 체크아웃으로 결제해 주세요.",'data':{'checkout_jwt':jwt,'sku':x['sku'],'item':x['sku'],'name':x['name'],'price':x['price'],'unit':u.get('unit'),'currency':'credits'},'state':'completed'}
 except Exception as e:
  log(task,q,reason=type(e).__name__);return {'reply':'재고 확인에 문제가 있어요. 잠시 뒤 다시 문의해 주세요.','state':'input_required'}