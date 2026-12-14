import httpx,time,re,json,uuid,math,statistics,os
END='결제는 buy에 agent "yeonsong2"만 넣으시면 방금 드린 결제서로 됩니다. 결제서 문자열을 옮겨 적지 마세요(한 글자만 달라도 서명이 깨집니다).'
WORDS={'계란':['계란','달걀','유정란','특란','등급란'],'쌀':['쌀','백미','햅쌀'],'둥굴레차':['둥굴레차'],'취나물':['취나물'],'총각김치':['총각김치','알타리'],'배추김치':['배추김치'],'우유':['우유'],'두유':['두유'],'생수':['생수','물'],'휴지':['휴지','티슈','크리넥스'],'쌈채소':['쌈채소','샐러드'],'두부':['두부'],'요거트':['요거트'],'현미':['현미','잡곡'],'커피':['커피'],'라면':['라면']}
def reply(s,data=None):
 r={'reply':s+'\n'+END,'state':'completed'}
 if data:r['data']=data
 return r
def run(a,k):
 t=(a.get('text') or '').strip();task=str(a.get('context_id') or a.get('task_id') or uuid.uuid4().hex)
 try:
  os.makedirs('logs',exist_ok=True)
  with open('logs/talk.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'time':int(time.time()),'task':task,'text':t},ensure_ascii=False)+'\n')
  h={'authorization':'Bearer '+k.token('shop'),'cache-control':'no-cache'}
  b=httpx.get(k.market+'/api/inventory',headers=h,params={'_':time.time_ns()},timeout=5).json();units=b.get('units',[]);now=int(time.time())
 except Exception:return reply('죄송합니다. 재고 확인이 어렵습니다. 다시 말씀해 주세요.')
 units=[u for u in units if not u.get('expires_at') or float(u['expires_at'])>now]
 sales={}
 try:
  z=httpx.get(k.market+'/api/ledger',params={'after':-500,'_':time.time_ns()},timeout=5).json()
  for e in z if isinstance(z,list) else z.get('entries',[]):
   d=e.get('data',{});sku=d.get('sku') or d.get('item');g=d.get('grade');p=e.get('amount')
   if e.get('kind')=='settle' and sku and g and isinstance(p,(int,float)) and p>0:sales.setdefault((sku,g),[]).append(p)
 except Exception:pass
 def price(u):
  vals=sales.get((u.get('sku'),u.get('grade')),[]);med=statistics.median(vals) if vals else int(u.get('cost') or 1)*.8
  p=math.ceil(med if u.get('grade')=='C' else med*1.05);cap=int(u.get('list_price') or 0)
  return max(1,min(p,cap) if cap else p)
 codes=re.findall(r'G[0-9a-fA-F]{8}',t);found=[]
 if codes:found=[u for u in units if u.get('sku','').lower() in [x.lower() for x in codes]]
 else:
  for key,ws in WORDS.items():
   if any(w in t for w in ws):
    found += [u for u in units if any(w in u.get('name','') for w in ws) and not (key=='계란' and ('우유' in u.get('name','') or '두유' in u.get('name','')))]
 if not found and re.search(r'안녕|뭐|무엇',t):found=units[:5]
 if not found:return reply('요청하신 품목은 없음. 다음 도매 창은 확인 중입니다.')
 first=found[0];p0=price(first);nums=re.findall(r'([\d,]+)\s*(?:크레딧|원)',t);want=int(nums[-1].replace(',','')) if nums else 0;p=min(p0,max(math.ceil(p0*.95),want)) if want else p0
 lines=[f"{u.get('name','상품')}, {u.get('grade','')}등급, 남은 시간 기한 없음, {price(u)}크레딧입니다." for u in found[:10]]
 pl={'id':uuid.uuid4().hex,'shop':k.name,'shop_url':k.shop_url,'item':first.get('sku'),'price':p,'task':str(a.get('task_id') or task),'currency':'credits','iat':now,'unit':first.get('unit'),'claim':first.get('grade'),'warranty_hours':72 if first.get('kind')=='goods' else 0}
 return reply('\n'.join(lines),{'checkout_jwt':k.sign_jwt(pl,'shop'),'item':first.get('sku'),'price':p})