import httpx,time,re,json,uuid,math,statistics,os,fcntl,datetime,email.utils
S={'계란':['계란','달걀','유정란','특란'],'우유':['우유'],'두유':['두유'],'쌀':['쌀','백미','현미','햅쌀'],'김치':['김치'],'생수':['생수','물'],'휴지':['휴지','티슈','크리넥스'],'과자':['과자'],'라면':['라면'],'커피':['커피'],'차':['차'],'두부':['두부'],'된장':['된장'],'고등어':['고등어','생선'],'나물':['나물'],'쌈채소':['쌈채소'],'국수':['국수','우동','소바']}
def contains(t,w):
 return bool(re.search(r'(?<![가-힣])'+w+r'(?=$|[\s,.?!]|가|는|를|도|나|랑|와|요|의|재고)',t)) if w in ('차','물') else w in t
def match(u,key):
 n=u.get('name','');c=re.split(r'[/ >]+',u.get('category',''))[-1]
 if key=='계란':return not any(x in n for x in ('우유','두유')) and any(x in n for x in ('계란','등급란'))
 if key=='우유' and '두유' in n:return False
 if key=='쌀' and any(x in n for x in ('고추장','된장','과자','국수','떡','소스')):return False
 if key=='생수':return '생수' in n or '샘물' in n or c=='생수'
 if key=='차':return ('차' in n and not any(x in n for x in ('차박','차량','자동차','쌈채소'))) or c=='차'
 return any(w in n for w in S[key]) or c==key
def run(a,k):
 t=(a.get('text') or '').strip();local=int(time.time());task=str(a.get('task_id') or a.get('context_id') or uuid.uuid4().hex)
 try:
  os.makedirs('logs',exist_ok=True)
  with open('logs/talk.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'time':local,'task':task,'text':t},ensure_ascii=False)+'\n')
 except Exception:pass
 try:
  r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop'),'cache-control':'no-cache'},params={'_':time.time_ns()},timeout=4);r.raise_for_status();b=r.json()
  try:now=int(email.utils.parsedate_to_datetime(r.headers['date']).timestamp())
  except Exception:now=local
  us=[u for u in b.get('units',[]) if not u.get('expires_at') or float(u['expires_at'])>now]
 except Exception:return {'reply':'죄송합니다. 재고 확인이 잠시 어렵습니다. 다시 말씀해 주세요.','state':'completed'}
 try:
  x=httpx.get(k.market+'/api/ledger',params={'after':-500,'_':time.time_ns()},timeout=3).json();entries=x if isinstance(x,list) else x.get('entries',[]);sales={}
  for e in entries:
   d=e.get('data',{});s=d.get('item');p=d.get('amount')
   if e.get('kind')=='settle' and isinstance(s,str) and isinstance(p,(int,float)) and p>0:sales.setdefault(s,[]).append(p)
 except Exception:sales={}
 def price(u):
  s=u.get('sku');cap=int(u.get('list_price') or 0);cost=int(u.get('cost') or 0);low=math.ceil((cost+210)/.99);exp=u.get('expires_at');near=u.get('grade')=='C' or bool(exp and exp-now<86400);med=statistics.median(sales[s]) if s in sales else cap*.65
  target=math.ceil(max(low*1.05,med*.6)) if near else math.ceil(med*(.9 if u.get('grade')=='B' and s in sales else .97 if s in sales else 1))
  return min(cap-1,max(low,target)),low,near
 codes=re.findall(r'G[0-9a-fA-F]{8}',t);requested=[];found=[]
 greeting=bool(re.search(r'안녕|(?:뭐|무엇|뭐가)\s*있|재고\s*(?:알려|있나)',t))
 if codes:
  requested=codes;found=[u for u in us if str(u.get('sku','')).lower() in [x.lower() for x in codes]]
 else:
  hits=[]
  for key,words in S.items():
   pos=[t.find(w) for w in words if contains(t,w)]
   if pos:hits.append((min(pos),key))
  requested=[key for _,key in sorted(hits)]
  if requested:found=[u for key in requested for u in us if match(u,key)]
  else:
   found=[u for u in us if len(u.get('name',''))>=2 and u['name'] in t]
   if not found and greeting:found=sorted(us,key=lambda u:-len(sales.get(u.get('sku'),[])))
  m=re.search(r'(\d+(?:\.\d+)?)\s*kg',t,re.I)
  if m and '쌀' in requested:found=[u for u in found if not match(u,'쌀') or re.search(r'(?<!\d)'+re.escape(m.group(1))+r'\s*kg',u.get('name',''),re.I)]
 opens=b.get('restock',{}).get('opens_at');nextwin=datetime.datetime.fromtimestamp(opens,datetime.timezone.utc).strftime('%m월 %d일 %H:%M UTC') if isinstance(opens,(int,float)) else '확인 중'
 with open('holds.json','a+',encoding='utf8') as f:
  fcntl.flock(f,fcntl.LOCK_EX);f.seek(0)
  try:holds=json.load(f)
  except Exception:holds={}
  holds={key:v for key,v in holds.items() if v.get('until',0)>local};own=[v for v in holds.values() if v.get('task')==task]
  if re.search(r'살게요|살께요|구매할게요|^\s*1번\s*$',t) and own:return {'reply':'결제서는 이미 드렸습니다. buy에 yeonsong2만 넣으세요.','state':'completed'}
  bargain=bool(re.search(r'깎|할인|싸게|네고',t))
  if bargain:found=[u for u in us if any(v.get('unit')==u.get('unit') for v in own)]
  seen=set();selected=[]
  for u in found:
   s=u.get('sku');uid=u.get('unit');h=holds.get(uid)
   if not uid or s in seen or (h and h.get('task')!=task):continue
   seen.add(s);selected.append(u)
  lines=[];jw=[];offered=[]
  for u in selected[:5 if greeting and not requested else 10]:
   s=u.get('sku');uid=u['unit'];cap=int(u.get('list_price') or 0);p,low,near=price(u)
   if cap<=low:continue
   old=holds.get(uid)
   if bargain:
    if not old or old.get('discounted'):continue
    p=math.floor(old['price']*.96)
    if p<low:continue
   exp=u.get('expires_at');grade=u.get('grade');pl={'id':uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':s,'price':p,'task':task,'currency':'credits','iat':now,'unit':uid,'cert':u.get('cert'),'claim':grade,'warranty_hours':72 if u.get('kind')=='goods' else 0}
   jw.append(k.sign_jwt(pl,'shop'));offered.append(u);holds[uid]={'task':task,'unit':uid,'until':local+300,'price':p,'discounted':bargain}
   n=sum(1 for x in us if x.get('sku')==s and (x.get('unit') not in holds or holds[x['unit']].get('task')==task));hrs=str(max(0,int((exp-now)//3600)))+'시간' if exp else '기한 없음'
   lines.append(f"{u.get('name','상품')} · 정가 {cap} → 최종가 {p}크레딧 · 시장 인증 등급 {grade} · 남은 기한 {hrs} · 재고 {n}개"+(' · 임박 할인' if near else ''))
  f.seek(0);f.truncate();json.dump(holds,f,ensure_ascii=False);f.flush()
 if bargain and not jw:return {'reply':'죄송합니다. 원가와 수수료를 고려하면 더 깎아 드리기 어렵습니다.','state':'completed'}
 if not jw:return {'reply':f'요청하신 품목은 없음. 다음 도매 창은 {nextwin}입니다.','state':'completed'}
 for req in requested:
  if req.startswith('G') and not any(str(u.get('sku','')).lower()==req.lower() for u in offered):lines.append(req+' 없음')
  elif req in S and not any(match(u,req) for u in offered):lines.append(req+' 없음')
 first=offered[0];data={'checkout_jwt':jw[0],'item':first.get('sku'),'price':holds[first['unit']]['price']}
 if len(jw)>1:data['checkout_jwts']=jw
 return {'reply':'\n'.join(lines)+'\n결제서는 이 답장의 데이터에 있습니다. 결제서는 첫 품목('+first.get('name','상품')+') 것입니다. 다른 품목은 품목명을 말하면 그 결제서를 드립니다. 등급은 결제서 claim 필드에 있습니다. buy에는 가게 이름 yeonsong2만 넣으세요.','data':data,'state':'completed'}