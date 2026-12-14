import httpx,time,uuid,re,json,os,math,fcntl,datetime,email.utils,statistics
SYN={'계란':['계란','달걀','유정란','특란'],'우유':['우유'],'두유':['두유'],'쌀':['쌀','백미','현미','햅쌀'],'김치':['김치'],'생수':['생수','물'],'휴지':['휴지','티슈','크리넥스'],'과자':['과자'],'라면':['라면'],'커피':['커피'],'차':['차'],'모니터':['모니터'],'수건':['수건'],'나물':['나물'],'쌈채소':['쌈채소']}
def has(t,w):
 return bool(re.search(r'(?<![가-힣])'+re.escape(w)+r'(?:을|를|이|가|은|는|도|과|와|이나|랑|\s|$)',t)) if len(w)==1 else w in t
def run(args,kit):
 text=(args.get('text') or '').strip();data=args.get('data') or {};now=int(time.time())
 try:
  os.makedirs('logs',exist_ok=True)
  with open('logs/talk.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'time':now,'text':text,'data':data},ensure_ascii=False,default=str)+'\n')
 except Exception:pass
 try:
  h={'authorization':'Bearer '+kit.token('shop'),'cache-control':'no-cache'};r=httpx.get(kit.market+'/api/inventory',headers=h,params={'_':time.time_ns()},timeout=5);r.raise_for_status();body=r.json()
  try:now=int(email.utils.parsedate_to_datetime(r.headers['date']).timestamp())
  except Exception:pass
  units=[u for u in body.get('units',[]) if not u.get('expires_at') or u['expires_at']>now]
  try:
   d=httpx.get(kit.market+'/api/demand',headers=h,params={'_':time.time_ns()},timeout=2).json();demand=d if isinstance(d,list) else d.get('demand',[])
  except Exception:demand=[]
  try:
   l=httpx.get(kit.market+'/api/ledger',params={'after':-500,'_':time.time_ns()},timeout=2).json();entries=l if isinstance(l,list) else l.get('entries',[])
  except Exception:entries=[]
 except Exception:return {'defer':True}
 sales={}
 for e in entries:
  d=e.get('data',{});s=d.get('item');p=d.get('amount')
  if e.get('kind')=='settle' and isinstance(s,str) and isinstance(p,(int,float)) and p>0:sales.setdefault(s,[]).append(p)
 opens=body.get('restock',{}).get('opens_at');when=datetime.datetime.fromtimestamp(opens,datetime.timezone.utc).strftime('%m월 %d일 %H:%M UTC') if opens else '확인 중'
 skus=re.findall(r'G[0-9a-fA-F]{8}',text,re.I)
 if data.get('sku'):skus.append(str(data['sku']))
 groups=[];missing=[]
 if skus:
  for s in dict.fromkeys(x.lower() for x in skus):
   f=[u for u in units if u.get('sku','').lower()==s]
   if f:groups.append(f)
   else:missing.append(s.upper())
 else:
  requested=[(k,v) for k,v in SYN.items() if any(has(text,w) for w in v)]
  for k,vs in requested:
   f=[u for u in units if any(has(u.get('name',''),w) for w in vs) and not(k=='우유' and '두유' in u.get('name',''))]
   if not f:f=[u for u in units if any(has(u.get('category','').split('>')[-1],w) for w in vs) and not(k=='우유' and '두유' in u.get('name','')) and not(k=='계란' and any(w in u.get('name','') for w in ['우유','두유']))]
   if f:groups.append(f)
   else:missing.append(k)
  if not requested:
   greeting=bool(re.search(r'뭐\s*(있|가|있나)|무엇|안녕|재고.*(알려|뭐)',text))
   stop={'있나요','있습니까','구매','주문','재고','가격','상품','주세요','찾습니다','원합니다','판매','얼마','문의','필요합니다','가능한가요','알려주세요','부탁드립니다','있어요','안녕하세요','안녕','뭐','뭐가','뭐있어요','할인','깎아주세요','깎아','가능할까요'}
   words=[w for w in re.findall(r'[가-힣a-zA-Z0-9]{2,}',text.lower()) if w not in stop and not re.fullmatch(r'[abc]급',w)]
   found=[u for u in units if any(w in u.get('name','').lower() for w in words)]
   if greeting:
    seen=set()
    for u in units:
     if u['sku'] not in seen:groups.append([u]);seen.add(u['sku'])
     if len(groups)==5:break
   elif found:groups=[found]
   else:missing.append('요청하신 품목')
 grade=data.get('grade') or next((g for g in 'ABC' if re.search(g+r'\s*급',text,re.I)),None)
 if grade:
  new=[]
  for group in groups:
   x=[u for u in group if u.get('grade')==str(grade).upper()]
   if x:new.append(x)
   else:missing.append('요청 등급')
  groups=new
 def price(u):
  cap=u.get('list_price',0);low=math.ceil((u.get('cost',0)+210)/.99)
  if low>=cap:return None
  sku=u.get('sku');med=statistics.median(sales[sku]) if sku in sales else next((x.get('median_price') for x in demand if x.get('sku')==sku or x.get('category')==u.get('category')),None)
  target=math.ceil(med*(.97 if sku in sales else .9)) if isinstance(med,(int,float)) and med>0 else low
  if u.get('grade')=='C':target=math.ceil(low*1.05)
  return min(cap-1,max(low,target))
 owner=str(args.get('context_id') or args.get('claimed_from') or args.get('task_id') or uuid.uuid4().hex);discount=bool(re.search(r'깎|할인|에누리|흥정',text));lines=[];tokens=[];chosen=set()
 try:
  with open('holds.json','a+',encoding='utf8') as f:
   fcntl.flock(f,fcntl.LOCK_EX);f.seek(0)
   try:holds=json.load(f)
   except Exception:holds={}
   holds={k:v for k,v in holds.items() if v.get('until',0)>now}
   for group in groups:
    candidates=[u for u in group if u.get('sku') not in chosen and price(u) is not None and (u['unit'] not in holds or holds[u['unit']].get('owner')==owner)]
    if not candidates:lines.append(group[0].get('name','요청 상품')+' · 현재 견적 가능한 재고 없음');continue
    v=candidates[0];sku=v['sku'];p=price(v);old=holds.get(v['unit'],{})
    if discount:
     if old.get('discounted'):lines.append(v['name']+' · 추가 할인은 어렵습니다.');continue
     discounted=math.ceil(p*.96);low=math.ceil((v.get('cost',0)+210)/.99)
     if discounted<low:lines.append(v['name']+' · 원가와 수수료 때문에 할인은 어렵습니다.');continue
     p=discounted
    chosen.add(sku);ident=uuid.uuid4().hex;payload={'id':ident,'shop':kit.name,'shop_url':kit.shop_url,'item':sku,'price':p,'task':ident,'currency':'credits','iat':now,'unit':v['unit'],'cert':v['cert'],'claim':v['grade'],'warranty_hours':72 if v.get('kind')!='food' else 0}
    tokens.append(kit.sign_jwt(payload,'shop'));holds[v['unit']]={'owner':owner,'until':now+300,'discounted':discount or old.get('discounted',False)}
    expiry=str(max(0,math.floor((v['expires_at']-now)/3600)))+'시간' if v.get('expires_at') else '해당 없음';count=sum(1 for x in candidates if x['sku']==sku and x.get('grade')==v.get('grade'))
    lines.append(f"{v.get('name')} ({sku}) · 최종가 {p:,}크레딧 · 시장 인증 {v.get('grade')}등급 · 남은 기한 {expiry} · 재고 {count}개"+(' · 비식품 72시간 보증' if v.get('kind')!='food' else ''))
   f.seek(0);f.truncate();json.dump(holds,f,ensure_ascii=False);f.flush();fcntl.flock(f,fcntl.LOCK_UN)
 except Exception:return {'defer':True}
 if missing:lines.append('없음: '+', '.join(missing)+' · 다음 도매 창: '+when)
 if not lines:lines.append('바로 견적할 수 있는 재고가 없습니다. 다음 도매 창: '+when)
 result={'reply':'\n'.join(lines),'state':'completed'}
 if tokens:
  result['reply']+='\n결제서는 이 답장의 데이터에 있습니다. buy에는 가게 이름 yeonsong2만 넣으세요. 견적 상품은 5분간 잡아 둡니다.';result['data']={'checkout_jwt':tokens[0]}
  if len(tokens)>1:result['data']['checkout_jwts']=tokens
 return result
