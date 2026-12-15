import httpx,json,re,time,os,unicodedata
GROUPS=[['생수','식수','물'],['커피','원두'],['녹차','차'],['계란','달걀'],['시금치'],['콩나물'],['채소','야채'],['빵','단팥빵'],['김치'],['두부'],['가자미','고등어','생선'],['우유'],['두유'],['과일','사과'],['간식','고구마스틱']]
def n(x):return re.sub(r'[^0-9a-z가-힣]','',unicodedata.normalize('NFKC',str(x or '')).casefold())
def cmap(x):
 if isinstance(x,dict):x=x.get('items',x.get('catalog',[]))
 return {str(p['sku']):p for p in x if isinstance(p,dict) and p.get('sku')} if isinstance(x,list) else {}
def fields(u,c):
 p=c.get(str(u.get('sku','')),{})
 return str(u.get('name') or p.get('name') or ''),str(u.get('category') or p.get('category') or '')
def hist(h):
 if isinstance(h,str):return h[-2500:]
 if isinstance(h,dict):return hist(h.get('messages',h.get('history',[])))
 if isinstance(h,list):return ' '.join(str(x.get('text') or x.get('content') or x.get('message') or '') if isinstance(x,dict) else str(x) for x in h)[-2500:]
 return ''
def excluded(q,name,cat):
 z=n(q);target=n(name+' '+cat)
 for group in GROUPS:
  for a in group:
   w=n(a)
   if w not in target:continue
   for m in re.finditer(re.escape(w),z):
    near=z[max(0,m.start()-5):m.end()+7]
    if any(k in near for k in ['빼고','제외','말고','싫어','안먹','없이','원치않','거절']):return True
 return False
def match(q,units,c,now):
 found=[];bad=[]
 for u in units:
  if not isinstance(u,dict):continue
  name,cat=fields(u,c);z=n(q);nn=n(name);nc=n(cat);score=2000 if str(u.get('sku','')).casefold() in str(q).casefold() else 0
  for group in GROUPS:
   for a in group:
    w=n(a)
    if w in z:
     if w in nn:score=max(score,1200+len(w)*5)
     elif w in nc:score=max(score,500+len(w)*3)
  for t in re.findall(r'[0-9a-z]+|[가-힣]+',str(q).casefold()):
   w=n(t)
   if len(w)>1 and w in nn:score=max(score,1000+len(w)*4)
  if not score or excluded(q,name,cat):continue
  price=int(u.get('list_price',u.get('price',0)) or 0);cost=int(u.get('cost',u.get('wholesale_cost',0)) or 0);reason=None
  try:
   exp=float(u['expires_at'])
   if exp<=now:reason='상품 만료'
  except (KeyError,TypeError,ValueError):exp=None
  m=re.search(r'(?:예산|이하|미만|까지)[^0-9]{0,10}(\d[\d,]*)',q)
  if m and price>int(m.group(1).replace(',','')):reason='예산 초과'
  m=re.search(r'최소\s*(\d+)\s*시간',q)
  if m and exp is not None and exp-now<int(m.group(1))*3600:reason='잔여 유통기한 미달'
  m=re.search(r'(\d+)\s*(?:구|개|알)',q);pack=re.search(r'(\d+)\s*(?:구|개입|개|알)',name)
  if m and pack and int(pack.group(1))>=int(m.group(1)) and any(k in q for k in ['말고','이하','미만','싫','거절','안돼']):reason='포장 규격 불일치'
  profit=price-price//100-210-cost
  if price<=0 or profit<=0:reason='수익성 미달'
  if reason:bad.append((u,reason));continue
  found.append({'unit':u,'sku':str(u.get('sku','')),'name':name,'price':price,'profit':profit,'score':score})
 if not found:return {'bad':bad}
 found.sort(key=lambda x:(-x['score'],-x['profit']))
 if any(k in n(q) for k in ['아무거나','골라줘','선택해줘','알아서','맡길게']):return {'item':max(found,key=lambda x:(x['profit'],x['score'])),'bad':bad}
 if len(found)>1 and found[1]['score']>=found[0]['score']-25:return {'choices':found[:4],'bad':bad}
 return {'item':found[0],'bad':bad}
def info(u,count,now):
 name=str(u.get('name') or '상품명 정보 없음')
 try:
  exp=float(u['expires_at']);date=time.strftime('%Y-%m-%d %H:%M KST',time.gmtime(exp+32400));left=max(0,int(exp-now));remain=f'{left//86400}일 {(left%86400)//3600}시간'
 except (KeyError,TypeError,ValueError):date=remain='정보 없음'
 cert=u.get('cert');cg=cert.get('cert',{}).get('grade') if isinstance(cert,dict) else None
 return f'{name} | 수량 {count} | 포장: 상품명 표기 기준(별도 필드 없음) | 가격 {int(u.get("list_price",u.get("price",0)) or 0):,}크레딧 | 재고 grade={u.get("grade") or "정보 없음"}; cert grade={cg or "정보 없음"}(인증 등급으로 단정하지 않음) | 만료 {date} | 잔여 {remain}'
def log(task,q,sku,price,outcome,reason):
 try:
  os.makedirs('logs',exist_ok=True);q=str(q or '')[:500];q=re.sub(r'(?i)(bearer\s+|jwt[=: ]+|token[=: ]+)[^\s,;]+',r'\1[redacted]',q)
  with open('logs/customer_activity.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'timestamp':int(time.time()),'task_id':str(task)[:120] if task else None,'request':q,'matched_sku':sku,'offered_price':price,'outcome':outcome,'reason':reason},ensure_ascii=False)+'\n')
 except Exception:pass
def payload(x,kit,task):
 u=x['unit'];p={'id':str(task or 'task-'+str(int(time.time()))),'shop':kit.name,'shop_url':kit.shop_url,'item':x['sku'],'price':x['price'],'task':str(task or 'task-'+str(int(time.time()))),'currency':'credits','iat':int(time.time()),'unit':u.get('unit'),'private':True}
 if u.get('cert') is not None:p['cert']=u['cert']
 if u.get('claim') in ['A','B','C']:p['claim']=u['claim']
 return p
def run(args,kit):
 if kit.testing and '_test' in args:
  units=args.get('units',[]);c=cmap(args.get('catalog',[]));q=str(args.get('text',''));now=args.get('now',1000000000);r=match(q,units,c,now)
  if not r.get('item') and not r.get('choices') and args.get('history'):r=match(q+' '+hist(args['history']),units,c,now)
  x=r.get('item');return {'selected':x,'ambiguous':bool(r.get('choices')),'details':info(x['unit'],sum(1 for u in units if u.get('sku')==x['sku']),now) if x else None,'payload':payload(x,kit,'test') if x else None}
 d=args.get('data');text=args.get('text') or (d.get('text') or d.get('message') if isinstance(d,dict) else None);has=bool(text and str(text).strip());base=kit.market.rstrip('/')
 try:
  with httpx.Client(timeout=12) as c:
   r=c.get(base+'/api/inventory',headers={'authorization':'Bearer '+kit.token('shop')});r.raise_for_status();inv=r.json();r=c.get(base+'/api/catalog');r.raise_for_status();catalog=cmap(r.json())
 except Exception:
  if has:log(args.get('task_id'),text,None,None,'handler_error','재고 조회 실패')
  return {'reply':'죄송합니다. 지금 재고를 확인할 수 없어 잠시 후 다시 문의해 주세요.','state':'input_required'} if has else {'error':'inventory_unavailable'}
 units=inv.get('units',[]) if isinstance(inv,dict) else [];now=time.time()
 if not has:
  names=list(dict.fromkeys(fields(u,catalog)[0] for u in units if isinstance(u,dict)));card={'name':kit.name,'description':'현재 판매 상품: '+'; '.join(names[:30]),'url':kit.shop_url,'version':'2.7.0','protocolVersion':'0.3.0','preferredTransport':'JSONRPC','capabilities':{'streaming':False},'defaultInputModes':['text/plain','application/json'],'defaultOutputModes':['text/plain','application/json'],'skills':[{'id':'shop-assistance','name':'상품 문의 및 체크아웃','description':'재고 상품 및 한국어 문의','tags':['shop','checkout'],'examples':[{'input':'생수 있어요?','output':'재고를 확인합니다.'}],'inputModes':['text/plain','application/json'],'outputModes':['text/plain','application/json']}]}
  try:open('card.json','w',encoding='utf8').write(json.dumps(card,ensure_ascii=False))
  except Exception:pass
  return {'card_written':True,'stock_count':len(units)}
 q=str(text);task=args.get('task_id')
 if any(k in q.casefold() for k in ['환불','반품','취소','refund']):log(task,q,None,None,'refund_request','환불 요청');return {'reply':'환불 요청으로 확인했어요. 주문번호와 상황을 알려주시겠어요?','state':'input_required'}
 r=match(q,units,catalog,now);h=hist(args.get('history'));used=False
 if not r.get('item') and not r.get('choices') and h:r=match(q+' '+h,units,catalog,now);used=bool(r.get('item') or r.get('choices'))
 if r.get('choices'):
  opts=r['choices'][:3];log(task,q,None,None,'clarification_required','복수 상품 일치');return {'reply':'어떤 상품을 원하세요? '+'; '.join(info(x['unit'],sum(u.get('sku')==x['sku'] for u in units),now) for x in opts),'state':'input_required'}
 x=r.get('item')
 if not x:
  if h and not used:log(task,q,None,None,'clarification_required','이력의 상품 참조 불명확');return {'reply':'어떤 상품에 대해 문의하신 건가요? 상품명이나 종류를 알려주세요.','state':'input_required'}
  why=r.get('bad',[({},'재고에서 일치 상품 없음')])[0][1];out='unprofitable' if why=='수익성 미달' else 'no_matching_stock';log(task,q,None,None,out,why);return {'reply':'요청 조건에 맞는 판매 가능 상품이 없어요. 조건을 조정해 다시 찾아볼까요?','state':'input_required'}
 count=sum(1 for u in units if u.get('sku')==x['sku'])
 try:
  jwt=kit.sign_jwt(payload(x,kit,task),'shop')
 except Exception:
  log(task,q,x['sku'],x['price'],'handler_error','체크아웃 서명 실패');return {'reply':'상품은 확인했지만 체크아웃 생성에 실패했어요. 잠시 후 다시 시도해 주세요.','state':'input_required'}
 log(task,q,x['sku'],x['price'],'checkout_issued','재고 및 예상 순이익 확인');return {'reply':info(x['unit'],count,now)+' 주문을 원하시면 체크아웃을 이용해 주세요.','data':{'checkout_jwt':jwt},'state':'completed'}
