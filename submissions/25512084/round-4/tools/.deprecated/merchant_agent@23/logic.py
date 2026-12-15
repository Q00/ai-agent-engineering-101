import httpx,json,re,time,os,uuid,unicodedata

def n(x): return re.sub(r'[^0-9a-z가-힣]','',unicodedata.normalize('NFKC',str(x or '')).casefold())
def items(x):
 if isinstance(x,list): return x
 if isinstance(x,dict):
  for k in ('units','items','inventory'):
   if isinstance(x.get(k),list): return x[k]
 return []
def htext(x):
 if isinstance(x,str): return x
 if isinstance(x,list): return ' '.join(htext(y) for y in x)
 if isinstance(x,dict): return ' '.join(htext(x[k]) for k in ('them','you','text','content','message','data','messages','history') if k in x)
 return ''
def log(task,q,sku,price,outcome,reason):
 try:
  os.makedirs('logs',exist_ok=True); q=re.sub(r'(?i)(bearer\s+|jwt[=: ]+|token[=: ]+)[^\s,;]+',r'\1[redacted]',str(q or '')[:500])
  with open('logs/customer_activity.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'timestamp':int(time.time()),'task_id':str(task)[:120] if task else None,'request':q,'matched_sku':sku,'offered_price':price,'outcome':outcome,'reason':reason},ensure_ascii=False)+'\n')
 except Exception: pass
def match(q,stock,now,prev=None):
 groups={}
 for u in stock:
  if isinstance(u,dict) and u.get('sku'): groups.setdefault(str(u['sku']),[]).append(u)
 found=[]; bad=[]; z=n(q); words=[n(t) for t in re.findall(r'[0-9a-z]+|[가-힣]+',q.casefold()) if len(n(t))>1]
 for sku,us in groups.items():
  us.sort(key=lambda x:(int(x.get('cost',x.get('wholesale_cost',0)) or 0),float(x.get('expires_at',1e30) or 1e30)))
  u=dict(us[0]); u['_count']=len(us); name=str(u.get('name') or ''); cat=str(u.get('category') or '')
  score=3000 if sku.casefold() in q.casefold() else (2400 if name and n(name) in z else 0)
  for w in words:
   if w in n(name): score=max(score,1300+len(w)*8)
   elif w in n(cat): score=max(score,450+len(w)*3)
  if prev and str(prev.get('sku'))==sku and len(words)<=4: score=max(score,1800)
  if not score: continue
  # Exclude only an explicitly negated preceding phrase, never a later requested product.
  neg=False
  for phrase in re.findall(r'([^,，。;；]+?)(?:말고|제외하고|제외|빼고|없이)',q):
   p=n(phrase)
   if p and (p in n(name+' '+cat) or any(w in n(name+' '+cat) and w in p for w in words if len(w)>1)): neg=True
  for term in re.findall(r'[가-힣]{2,}|[0-9a-z]{2,}',q.casefold()):
   if n(term) in n(name+' '+cat):
    pos=q.casefold().find(term); tail=q[pos+len(term):pos+len(term)+8]
    if any(k in tail for k in ('빼고','제외','말고','싫어','안먹','없이','거절')): neg=True
  if neg: bad.append((u,'고객 제외 조건')); continue
  price=int(u.get('list_price',u.get('price',0)) or 0); cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0); reason=None
  try: exp=float(u['expires_at'])
  except (KeyError,TypeError,ValueError): exp=None
  if exp is not None and exp<=now: reason='상품 만료'
  for cap in re.findall(r'(?:예산|최대|이하|까지|넘지\s*않게)\s*[:：]?\s*([0-9][0-9,]*)',q):
   if price>int(cap.replace(',','')): reason='예산 초과'
  m=re.search(r'(?:최소|적어도|이상)\s*(\d+)\s*시간',q)
  if m and exp is not None and exp-now<int(m.group(1))*3600: reason='잔여 유통기한 미달'
  m=re.search(r'(\d+)\s*(?:개|팩|봉|병|구|알)',q)
  if m and int(m.group(1))>len(us): reason='요청 수량 부족'
  profit=price-price//100-210-cost
  if price<=0 or profit<=0: reason='수익성 미달'
  if reason: bad.append((u,reason)); continue
  found.append({'unit':u,'sku':sku,'name':name,'price':price,'profit':profit,'score':score})
 if not found:return {'bad':bad}
 if any(k in q for k in ('아무거나','골라줘','선택해줘','알아서','맡길게','대신 골라')): return {'item':max(found,key=lambda x:(x['profit'],x['score'])),'bad':bad}
 found.sort(key=lambda x:(-x['score'],-x['profit']))
 if len(found)>1 and found[1]['score']>=found[0]['score']-25:return {'choices':found[:4],'bad':bad}
 return {'item':found[0],'bad':bad}
def detail(u,now):
 try:
  exp=float(u['expires_at']); date=time.strftime('%Y-%m-%d %H:%M KST',time.gmtime(exp+32400)); left=max(0,int(exp-now)); remain=f'{left//86400}일 {(left%86400)//3600}시간'
 except (KeyError,TypeError,ValueError): date=remain='정보 없음'
 cert=u.get('cert'); cg=cert.get('cert',{}).get('grade') if isinstance(cert,dict) else None
 return f"{u.get('name') or '상품명 정보 없음'} | 포장: 상품명 표기 기준 | 재고 {u.get('_count',1)}개 | 재고 등급 {u.get('grade') or '정보 없음'} | 인증 등급 {cg or '정보 없음'} | 가격 {int(u.get('list_price',u.get('price',0)) or 0):,}크레딧 | 만료 {date} | 잔여 유통기한 {remain}"
def run(args,kit):
 data=args.get('data'); q=args.get('text') or (data.get('text') or data.get('message') if isinstance(data,dict) else '')
 context=args.get('history') or args.get('context') or {}; task=args.get('task_id') or (data.get('task_id') if isinstance(data,dict) else None)
 if not str(q or '').strip(): q=htext(context)
 q=str(q or '').strip()
 if not q:return {'reply':'찾으시는 상품이나 조건을 알려주시면 재고를 확인해 드릴게요.','state':'input_required'}
 try:
  with httpx.Client(timeout=12) as client:
   resp=client.get(kit.market.rstrip('/')+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')}); resp.raise_for_status(); body=resp.json()
  stock=items(body.get('units',body) if isinstance(body,dict) else body); now=time.time(); prev=None
  if context:
   old=match(htext(context),stock,now).get('item'); prev=old.get('unit') if old else None
  result=match(q,stock,now,prev)
  if not result.get('item') and not result.get('choices') and context: result=match(htext(context)+' '+q,stock,now,prev)
  if result.get('choices'):
   cs=result['choices']; log(task,q,None,None,'input_required','복수 후보')
   return {'reply':'조건에 맞는 상품이 여러 가지예요: '+' / '.join(x['name'] for x in cs)+' 중 어떤 상품을 원하시나요?','data':{'choices':[{'sku':x['sku'],'name':x['name'],'price':x['price']} for x in cs]},'state':'input_required'}
  x=result.get('item')
  if not x:
   bad=result.get('bad') or []; why=bad[0][1] if bad else '요청 조건에 맞는 판매 가능 상품 없음'; log(task,q,None,None,'input_required',why)
   return {'reply':'요청 조건에 맞는 판매 가능 상품을 찾지 못했어요. 상품이나 조건을 바꿔 다시 찾아볼까요?','state':'input_required'}
  u=x['unit']; payload={'id':'checkout-'+uuid.uuid4().hex,'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':x['price'],'task':str(task or uuid.uuid4().hex),'currency':'credits','iat':int(time.time()),'unit':u.get('unit')}
  if u.get('cert') is not None: payload['cert']=u['cert']
  if u.get('claim') in ('A','B','C'): payload['claim']=u['claim']
  jwt=kit.sign_jwt(payload,'shop'); log(task,q,x['sku'],x['price'],'offered','수익성 및 재고 확인')
  return {'reply':detail(u,now)+' 원하시면 아래 체크아웃으로 결제해 주세요.','data':{'checkout_jwt':jwt,'sku':x['sku'],'item':x['sku'],'name':x['name'],'price':x['price'],'unit':u.get('unit'),'currency':'credits'},'state':'input_required'}
 except Exception as e:
  log(task,q,None,None,'error',type(e).__name__); return {'reply':'재고 확인에 잠시 문제가 생겼어요. 조금 뒤 다시 문의해 주세요.','state':'input_required'}
