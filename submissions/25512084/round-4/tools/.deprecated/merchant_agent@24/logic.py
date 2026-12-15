import httpx,json,re,time,os,uuid,unicodedata
N=lambda s:re.sub(r'[^0-9a-z가-힣]','',unicodedata.normalize('NFKC',str(s or '')).casefold())
def text(x):
 if isinstance(x,str):return x
 if isinstance(x,list):return ' '.join(map(text,x))
 if isinstance(x,dict):return ' '.join(text(x[k]) for k in ('them','you','text','content','message','data','messages','history') if k in x)
 return ''
def log(task,q,sku,price,outcome,reason):
 try:
  q=str(q or '')[:500];q=re.sub(r'(?i)(bearer\s+)[^\s,;]+',r'\1[redacted]',q);q=re.sub(r'(?i)\b(jwt|token|access_token|refresh_token|api[_-]?key|authorization|signature|secret|private[_-]?key)\s*[=:：]\s*[^\s,;]+',r'\1=[redacted]',q);q=re.sub(r'(?i)eyJ[\w-]{8,}\.[\w-]+\.[\w-]+','[redacted JWT]',q)
  os.makedirs('logs',exist_ok=True)
  with open('logs/customer_activity.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'timestamp':int(time.time()),'task_id':str(task)[:120] if task else None,'request':q,'matched_sku':sku,'offered_price':price,'outcome':outcome,'reason':reason},ensure_ascii=False)+'\n')
 except Exception:pass
def choose(q,stock,now,prev=None):
 groups={}
 for u in stock:
  if isinstance(u,dict) and u.get('sku'):groups.setdefault(str(u['sku']),[]).append(u)
 z=N(q); words=[N(w) for w in re.findall(r'[0-9a-z]+|[가-힣]+',q.casefold()) if len(N(w))>1]; aliases={'야채':'채소','달걀':'계란','삼겹살':'돼지고기','돈육':'돼지고기','한우':'소고기','생선':'수산','해산물':'수산','과자':'간식','베이커리':'빵','생필품':'생활용품','간편식':'즉석식품'}; words += [N(v) for k,v in aliases.items() if N(k) in z]
 caps=[int(v.replace(',','')) for v in re.findall(r'(?:예산|최대|이하|까지|이내|한도)\s*[:：]?\s*([\d,]+)',q)]; hm=re.search(r'(?:최소|적어도|이상)\s*(\d+)\s*시간',q); gm=re.search(r'(?:등급|품질)\s*([ABC])\s*급?|([ABC])\s*등급',q,re.I); grade=(gm.group(1) or gm.group(2)).upper() if gm else None
 qm=re.search(r'(?:주문|구매| 수량|필요)[^0-9]{0,8}(\d+)\s*(?:개|팩|봉|병|세트|통|박스)',q); qty=int(qm.group(1)) if qm else 1; found=[];bad=[]
 for sku,group in groups.items():
  eligible=[]
  for raw in group:
   u=dict(raw);name=str(u.get('name') or '');cat=str(u.get('category') or '');target=N(name+' '+cat);score=3200 if sku.casefold() in q.casefold() else (2500 if name and N(name) in z else 0)
   for w in words:
    if w in N(name):score=max(score,1400+len(w)*8)
    elif w in N(cat):score=max(score,500+len(w)*4)
   if prev and str(prev.get('sku'))==sku and len(words)<=4:score=max(score,1700)
   if not score:continue
   reject=False
   for c in re.split(r'[,，。;；]|그리고|또는',q):
    for mark in ('말고','제외하고','제외','빼고','없이','싫어','안먹','안 먹','거절'):
     if mark in c and any(N(w) in target for w in re.findall(r'[가-힣]{2,}|[0-9a-z]{2,}',c.split(mark,1)[0])):reject=True
   if reject:bad.append((u,'고객 제외 조건'));continue
   price=int(u.get('list_price',u.get('price',0)) or 0);cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0)
   try:exp=float(u['expires_at']) if u.get('expires_at') is not None else None
   except (ValueError,TypeError):exp=None
   why='상품 만료' if exp is not None and exp<=now else None
   if caps and any(price>v for v in caps):why='예산 초과'
   if hm and (exp is None or exp-now<int(hm.group(1))*3600):why='잔여 유통기한 미달'
   if grade and str(u.get('grade','')).upper()!=grade:why='요청 등급 미달'
   if qty>len(group):why='요청 수량 부족'
   profit=price-price//100-210-cost
   if price<=0 or profit<=0:why='수익성 미달'
   if why:bad.append((u,why));continue
   u['_count']=len(group);eligible.append({'unit':u,'sku':sku,'name':name,'price':price,'profit':profit,'score':score})
  if eligible:found.append(max(eligible,key=lambda x:(x['score'],x['profit'])))
 if not found:return {'bad':bad}
 if any(k in q for k in ('아무거나','골라줘','선택해줘','알아서','맡길게')):return {'item':max(found,key=lambda x:(x['profit'],x['score'])),'bad':bad}
 found.sort(key=lambda x:(-x['score'],-x['profit']))
 if len(found)>1 and found[1]['score']>=found[0]['score']-25:return {'choices':found[:4],'bad':bad}
 return {'item':found[0],'bad':bad}
def run(args,kit):
 d=args.get('data') or {};ctx=args.get('history') or args.get('context') or {};q=args.get('text') or (d.get('text') or d.get('message') if isinstance(d,dict) else '') or text(ctx);q=str(q or '').strip();task=args.get('task_id') or (d.get('task_id') if isinstance(d,dict) else None)
 try:
  with httpx.Client(timeout=12) as c:r=c.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});r.raise_for_status();body=r.json()
  stock=body.get('units',body) if isinstance(body,dict) else body;stock=stock if isinstance(stock,list) else [];now=time.time()
  if not q:
   names=list(dict.fromkeys(str(u.get('name')) for u in stock if isinstance(u,dict) and u.get('name')));card={'name':kit.name,'description':'현재 재고: '+(', '.join(names[:30]) if names else '재고 없음'),'url':kit.shop_url,'skills':[]}
   try:
    with open('card.json','w',encoding='utf8') as f:json.dump(card,f,ensure_ascii=False)
   except Exception:pass
   return {'reply':'현재 재고 정보를 Agent Card에 반영했습니다.','state':'completed'}
  if re.search(r'환불|환급|취소|반품',q):
   log(task,q,None,None,'input_required','환불 요청: 주문 확인 필요');return {'reply':'주문 ID와 결제 상태를 알려주시면 거래를 확인하겠습니다. 확인 전에는 환불을 약속하거나 중복 처리하지 않겠습니다.','state':'input_required'}
  prev=None
  if ctx:
   old=choose(text(ctx),stock,now).get('item');prev=old.get('unit') if old else None
  res=choose(q,stock,now,prev)
  if not res.get('item') and not res.get('choices') and ctx:res=choose(text(ctx)+' '+q,stock,now,prev)
  if res.get('choices'):
   cs=res['choices'];log(task,q,None,None,'input_required','복수 후보');return {'reply':'조건에 맞는 상품이 여러 가지예요: '+' / '.join(x['name'] for x in cs)+' 중 어떤 상품을 원하시나요?','data':{'choices':[{'sku':x['sku'],'name':x['name'],'price':x['price']} for x in cs]},'state':'input_required'}
  x=res.get('item')
  if not x:
   bad=res.get('bad') or [];why=bad[0][1] if bad else '요청 조건에 맞는 판매 가능 상품 없음';log(task,q,None,None,'input_required',why);return {'reply':'요청 조건에 맞는 판매 가능 상품을 찾지 못했어요. 조건을 바꿔 다시 문의해 주세요.','data':{'available':bool(stock),'reason':why},'state':'input_required'}
  u=x['unit'];exp=u.get('expires_at');date='정보 없음';remain='정보 없음'
  try:e=float(exp);date=time.strftime('%Y-%m-%d %H:%M KST',time.gmtime(e+32400));left=max(0,int(e-now));remain=f'{left//86400}일 {(left%86400)//3600}시간'
  except (ValueError,TypeError):pass
  cert=u.get('cert');cg=cert.get('cert',{}).get('grade') if isinstance(cert,dict) and isinstance(cert.get('cert'),dict) else None
  payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':x['price'],'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':u.get('unit')}
  if u.get('cert') is not None:payload['cert']=u['cert']
  if u.get('claim') in ('A','B','C'):payload['claim']=u['claim']
  jwt=kit.sign_jwt(payload,'shop');log(task,q,x['sku'],x['price'],'offered','판매 가능 재고 및 수익성 확인')
  reply=f"{x['name']} | 포장 {u.get('package_size') or u.get('unit') or '정보 없음'} | 재고 {u['_count']}개 | 재고 등급 {u.get('grade') or '정보 없음'} | 인증 등급 {cg or '정보 없음'} | 가격 {x['price']:,}크레딧 | 만료 {date} | 잔여 {remain}. 원하시면 아래 체크아웃으로 결제해 주세요."
  return {'reply':reply,'data':{'checkout_jwt':jwt,'sku':x['sku'],'item':x['sku'],'name':x['name'],'price':x['price'],'unit':u.get('unit'),'currency':'credits'},'state':'completed'}
 except Exception as e:
  log(task,q,None,None,'error',type(e).__name__);return {'reply':'재고 확인에 잠시 문제가 생겼어요. 조금 뒤 다시 문의해 주세요.','state':'input_required'}