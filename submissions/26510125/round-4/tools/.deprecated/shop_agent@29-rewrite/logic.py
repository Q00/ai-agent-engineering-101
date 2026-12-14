import httpx,time,re,json,uuid,math,statistics,os,fcntl,datetime,email.utils
END='결제는 buy에 agent "yeonsong2"만 넣으시면 방금 드린 결제서로 됩니다. 결제서 문자열을 옮겨 적지 마세요(한 글자만 달라도 서명이 깨집니다).'
WORDS={'계란':['계란','달걀','유정란','특란','등급란'],'쌀':['쌀','백미','햅쌀'],'둥굴레차':['둥굴레차'],'취나물':['취나물'],'총각김치':['총각김치','알타리'],'배추김치':['배추김치'],'우유':['우유'],'두유':['두유'],'생수':['생수','물'],'휴지':['휴지','티슈','크리넥스'],'쌈채소':['쌈채소','샐러드'],'두부':['두부'],'요거트':['요거트'],'현미':['현미','잡곡'],'커피':['커피'],'라면':['라면']}
def reply(s,data=None):
 r={'reply':s+'\n'+END,'state':'completed'}
 if data:r['data']=data
 return r
def run(a,k):
 t=(a.get('text') or '').strip(); now=int(time.time()); task=str(a.get('context_id') or a.get('task_id') or uuid.uuid4().hex)
 try:
  r=httpx.get(k.market+'/api/inventory',headers={'authorization':'Bearer '+k.token('shop'),'cache-control':'no-cache'},params={'_':time.time_ns()},timeout=5);r.raise_for_status();b=r.json(); units=[u for u in b.get('units',[]) if not u.get('expires_at') or float(u['expires_at'])>now]
 except Exception:return reply('죄송합니다. 재고 확인이 어렵습니다. 다시 말씀해 주세요.')
 try:
  x=httpx.get(k.market+'/api/ledger',params={'after':-500,'_':time.time_ns()},timeout=5).json(); sales={}
  for e in x if isinstance(x,list) else x.get('entries',[]):
   d=e.get('data',{}); sku=d.get('sku') or d.get('item'); g=d.get('grade'); p=d.get('amount')
   if e.get('kind')=='settle' and sku and g and isinstance(p,(int,float)) and p>0:sales.setdefault((sku,g),[]).append(p)
 except Exception:sales={}
 def price(u):
  vals=sales.get((u.get('sku'),u.get('grade')),[]); cost=int(u.get('cost') or 0); med=statistics.median(vals) if vals else None
  p=math.ceil(med if u.get('grade')=='C' else med*1.05) if med is not None else math.ceil(cost*.8)
  if u.get('list_price'):p=min(p,int(u['list_price']))
  return max(1,p)
 codes=re.findall(r'G[0-9a-fA-F]{8}',t); requested=[]
 for key,ws in WORDS.items():
  if any(w in t for w in ws):requested.append(key)
 def match(u,key):
  n=u.get('name','')
  if key=='계란':return ('계란' in n or '등급란' in n) and '우유' not in n and '두유' not in n
  if key=='우유':return '우유' in n and '두유' not in n
  if key=='쌀':return ('쌀' in n or '백미' in n) and not any(z in n for z in ['고추장','된장','과자'])
  if key=='생수':return '생수' in n or '샘물' in n
  return any(w in n for w in WORDS[key])
 if codes:found=[u for u in units if u.get('sku','').lower() in [c.lower() for c in codes]]
 elif requested:found=[u for key in requested for u in units if match(u,key)]
 elif re.search(r'안녕|뭐\s*있|무엇.*있',t):found=sorted(units,key=lambda u:-len(sales.get((u.get('sku'),u.get('grade')),[])))
 else:found=[]
 if not found:return reply('요청하신 품목은 없음. 다음 도매 창은 확인 중입니다.')
 chosen=[];seen=set()
 for u in sorted(found,key=lambda z:price(z)):
  if u.get('unit') and u.get('sku') not in seen:chosen.append(u);seen.add(u.get('sku'))
 chosen=chosen[:5 if not requested and not codes else 10]; first=chosen[0]; p=price(first)
 lines=[f"{u.get('name','상품')}, {u.get('grade')}등급, 남은 시간 {'기한 없음'}, {price(u) if u is not first else p}크레딧입니다." for u in chosen]
 pl={'id':uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':first.get('sku'),'price':p,'task':str(a.get('task_id') or task),'currency':'credits','iat':now,'unit':first['unit'],'claim':first.get('grade'),'warranty_hours':72 if first.get('kind')=='goods' else 0}
 jwt=k.sign_jwt(pl,'shop')
 return reply('\n'.join(lines),{'checkout_jwt':jwt,'item':first['sku'],'price':p})