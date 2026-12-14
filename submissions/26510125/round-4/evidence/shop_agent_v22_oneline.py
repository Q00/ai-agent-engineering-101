import httpx,time,re,json,uuid,math,statistics,os,fcntl,datetime,email.utils
END='결제는 buy에 agent "yeonsong2"만 넣으시면 방금 드린 결제서로 됩니다. 결제서 문자열을 옮겨 적지 마세요(한 글자만 달라도 서명이 깨집니다).'
WORDS={'계란':['계란','달걀','유정란','특란','등급란'],'쌀':['쌀','백미','햅쌀'],'둥굴레차':['둥굴레차'],'취나물':['취나물'],'총각김치':['총각김치','알타리'],'배추김치':['배추김치'],'우유':['우유'],'두유':['두유'],'생수':['생수','물'],'휴지':['휴지','티슈','크리넥스'],'쌈채소':['쌈채소','샐러드'],'두부':['두부'],'요거트':['요거트'],'현미':['현미','잡곡'],'커피':['커피'],'라면':['라면']}
def reply(s,data=None):
 r={'reply':s+'\n'+END,'state':'completed'}
 if data:r['data']=data
 return r
def run(a,k):
 t=(a.get('text') or '').strip(); local=int(time.time()); task=str(a.get('context_id') or a.get('task_id') or uuid.uuid4().hex)
 try:
  os.makedirs('logs',exist_ok=True)
  with open('logs/talk.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'time':local,'task':task,'text':t},ensure_ascii=False)+'\n')
 except Exception:pass
 try:
  r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop'),'cache-control':'no-cache'},params={'_':time.time_ns()},timeout=5);r.raise_for_status();b=r.json()
  try:now=int(email.utils.parsedate_to_datetime(r.headers['date']).timestamp())
  except Exception:now=local
  units=[u for u in b.get('units',[]) if not u.get('expires_at') or float(u['expires_at'])>now]
 except Exception:return reply('죄송합니다. 재고 확인이 어렵습니다. 다시 말씀해 주세요.')
 sales={}
 try:
  x=httpx.get(k.market+'/api/ledger',params={'after':-500,'_':time.time_ns()},timeout=5).json()
  for e in x if isinstance(x,list) else x.get('entries',[]):
   d=e.get('data',{}); sku=d.get('sku') or d.get('item'); p=d.get('amount'); g=d.get('grade')
   if e.get('kind')=='settle' and sku and g and isinstance(p,(int,float)) and p>0:sales.setdefault((sku,g),[]).append(p)
 except Exception:pass
 def price(u):
  cap=int(u.get('list_price') or 0); cost=int(u.get('cost') or 0); low=math.ceil(cost/.964); vals=sales.get((u.get('sku'),u.get('grade')),[])
  med=statistics.median(vals) if vals else None
  if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))
  base=math.ceil(med*1.05)
  if u.get('sku')=='G08f8a849':base=max(base,16500)
  if u.get('grade')!='C' and u.get('supplied_at') and 172800-(now-int(u['supplied_at']))%172800<=21600:base=math.ceil(med*.95)
  if med*.97>=low:base=max(base,low)
  return min(cap,base) if cap>0 and (med*.97<low or cap>=low) else None
 def match(u,key):
  n=u.get('name','')
  if key=='계란':return ('계란' in n or '등급란' in n) and '우유' not in n and '두유' not in n
  if key=='우유':return '우유' in n and '두유' not in n
  if key=='쌀':return ('쌀' in n or '백미' in n) and not any(z in n for z in ['고추장','된장','과자'])
  if key=='생수':return '생수' in n or '샘물' in n
  return any(w in n for w in WORDS[key])
 codes=re.findall(r'G[0-9a-fA-F]{8}',t); hits=[]
 for key,ws in WORDS.items():
  positions=[t.find(w) for w in ws if w in t and (w!='물' or re.search(r'(?<![가-힣])물(?![가-힣])',t))]
  if positions:hits.append((min(positions),key))
 hits.sort(); requested=[q for _,q in hits]
 greeting=bool(re.search(r'안녕|뭐\s*있|무엇.*있|뭐가\s*있',t)) and not requested and not codes
 specific=[]
 for u in units:
  name=u.get('name',''); chunks=[x for x in re.split(r'[\s/\[\]]+',name) if len(x)>=3 and not re.fullmatch(r'[\d\W]+',x)]
  if any(x in t for x in chunks):specific.append(u.get('sku'))
 if codes:found=[u for u in units if u.get('sku','').lower() in [c.lower() for c in codes]]
 elif requested:found=[u for key in requested for u in units if match(u,key)]
 elif specific:found=[u for u in units if u.get('sku') in specific]
 elif greeting:found=sorted(units,key=lambda u:-sum(len(v) for (s,g),v in sales.items() if s==u.get('sku')))
 else:found=[]
 if specific and requested:
  exact=[u for u in found if u.get('sku') in specific]
  if exact:found=exact
 m=re.search(r'(\d+(?:\.\d+)?)\s*(구|kg|롤)',t,re.I)
 if m:
  n,measure=m.groups(); found=[u for u in found if re.search(r'(?<!\d)'+re.escape(n)+r'\s*'+measure,u.get('name',''),re.I)]
 nexttime=b.get('restock',{}).get('opens_at'); nxt=datetime.datetime.fromtimestamp(nexttime,datetime.timezone.utc).strftime('%m월 %d일 %H:%M UTC') if isinstance(nexttime,(int,float)) else '확인 중'
 with open('holds.json','a+',encoding='utf8') as f:
  fcntl.flock(f,fcntl.LOCK_EX);f.seek(0)
  try:holds=json.load(f)
  except Exception:holds={}
  holds={i:v for i,v in holds.items() if v.get('until',0)>local}; own=[v for v in holds.values() if v.get('task')==task]
  if re.search(r'살게요|살께요|구매할게요',t) and own and not requested and not codes:return reply('결제서는 이미 드렸습니다. buy에 yeonsong2만 넣으세요')
  bargain=bool(re.search(r'깎|할인|싸게|네고',t))
  if (bargain or not found) and own:found=[u for u in units if u.get('unit')==own[-1].get('unit')]
  chosen=[];seen=set()
  for u in sorted(found,key=lambda x:(price(x) is None,price(x) or 10**12,x.get('expires_at') or 10**12)):
   uid=u.get('unit'); sku=u.get('sku'); p=price(u)
   if not uid or sku in seen or p is None or (uid in holds and holds[uid].get('task')!=task):continue
   chosen.append(u);seen.add(sku)
  if not chosen:return reply('요청하신 품목은 없음. 다음 도매 창은 '+nxt+'입니다.')
  chosen=chosen[:5 if greeting else 10];first=chosen[0];p=price(first);low=math.ceil(int(first.get('cost') or 0)/.964)
  extra=''
  if bargain:
   minp=math.ceil(low*1.05); nums=re.findall(r'([\d,]+)\s*(?:크레딧|원)',t);want=int(nums[-1].replace(',','')) if nums else 0
   med=statistics.median(sales[(first['sku'],first['grade'])]); floor=low if med*.97>=low else 0
   p=min(int(first['list_price']),max(minp,want,floor))
   if want<minp:extra='최저 '+str(p)+'크레딧까지 가능합니다.\n'
  lines=[]
  for u in chosen:
   q=p if u is first else price(u); exp=u.get('expires_at'); hrs=str(max(0,int((exp-now)//3600)))+'시간' if exp else '기한 없음'
   lines.append(f"{u.get('name','상품')}, {u.get('grade')}등급, 남은 시간 {hrs}, {q}크레딧입니다."+(' 임박 할인.' if u.get('grade')=='C' or (exp and exp-now<86400) else ''))
  if re.search(r'포장|중량|한 팩|한 개',t) and not requested:lines.append('상품명에 적힌 용량이며 한 개 단위로 판매합니다.')
  pl={'id':uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':first.get('sku'),'price':p,'task':str(a.get('task_id') or task),'currency':'credits','iat':now,'unit':first['unit'],'claim':first.get('grade'),'warranty_hours':72 if first.get('kind')=='goods' else 0}
  jwt=k.sign_jwt(pl,'shop'); holds[first['unit']]={'task':task,'unit':first['unit'],'until':local+300,'price':p};f.seek(0);f.truncate();json.dump(holds,f,ensure_ascii=False);f.flush()
 return reply(extra+'\n'.join(lines),{'checkout_jwt':jwt,'item':first['sku'],'price':p})