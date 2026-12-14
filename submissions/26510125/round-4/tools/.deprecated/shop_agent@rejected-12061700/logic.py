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
   d=e.get('data',{});sku=d.get('sku') or d.get('item');p=d.get('amount');g=d.get('grade')
   if e.get('kind')=='settle' and sku and g and isinstance(p,(int,float)) and p>0:sales.setdefault((sku,g),[]).append(p)
 except Exception:pass
 def price(u):
  cap=int(u.get('list_price') or 0);cost=int(u.get('cost') or 0);low=math.ceil(cost/.964);vals=sales.get((u.get('sku'),u.get('grade')),[]);med=statistics.median(vals) if vals else None
  if med is None:return max(1,min(cap,math.ceil(cost*.5))) if cap>0 else max(1,math.ceil(cost*.5))
  base=math.ceil(med*1.05)
  if u.get('sku')=='G08f8a849':base=max(base,16500)
  if u.get('grade')!='C' and u.get('supplied_at') and 172800-(now-int(u['supplied_at']))%172800<=21600:base=math.ceil(med*.95)
  if med*.97>=low:base=max(base,low)
  return min(cap,base) if cap>0 and (med*.97<low or cap>=low) else None
 return reply('요청하신 품목은 없음. 다음 도매 창은 확인 중입니다.')
